import hashlib
import json

from fastapi import Header, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from models import IdempotencyRecord

MAX_KEY_LENGTH = 255


def require_idempotency_key(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> str:
    if idempotency_key is None or not idempotency_key.strip():
        raise HTTPException(status_code=422, detail="Idempotency-Key header is required")
    key = idempotency_key.strip()
    if len(key) > MAX_KEY_LENGTH:
        raise HTTPException(status_code=422, detail=f"Idempotency-Key must be at most {MAX_KEY_LENGTH} characters")
    return key


class Idempotency:
    def __init__(self, session, user_id, key, request: Request, payload: str = ""):
        self.session = session
        self.user_id = user_id
        self.key = key
        fingerprint = f"{request.method} {request.url.path} {payload}"
        self.scope = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()
        self.record = None

    def _find(self):
        return self.session.query(IdempotencyRecord).filter_by(
            user_id=self.user_id, key=self.key
        ).first()

    def _replay(self, record):
        if record.scope != self.scope:
            raise HTTPException(
                status_code=409,
                detail="Idempotency key already used with a different request",
            )
        return JSONResponse(status_code=record.status_code, content=json.loads(record.response_body))

    def start(self):
        # Claim the key with a UNIQUE insert inside the business transaction.
        # Concurrent requests with the same key block on this write; the loser
        # gets IntegrityError, rolls back and replays the winner's response.
        # If the business logic fails, the whole transaction rolls back and the
        # key stays available for a retry.
        record = self._find()
        if record is not None:
            return self._replay(record)

        self.record = IdempotencyRecord(
            user_id=self.user_id,
            key=self.key,
            scope=self.scope,
            status_code=200,
            response_body="",
        )
        self.session.add(self.record)
        try:
            self.session.flush()
        except IntegrityError:
            self.session.rollback()
            winner = self._find()
            if winner is None:
                raise
            return self._replay(winner)
        return None

    def finish(self, body, status_code: int = 200):
        # Return the encoded payload so FastAPI doesn't serialize ORM objects
        # after commit expires them.
        encoded = jsonable_encoder(body)
        self.record.status_code = status_code
        self.record.response_body = json.dumps(encoded)
        self.session.commit()
        return encoded
