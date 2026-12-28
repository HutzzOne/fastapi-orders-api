import os
import tempfile
import uuid

_db_dir = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_db_dir, 'test.db')}"
os.environ.setdefault("SECRET_KEY", "test-secret-key-with-at-least-32-bytes")
os.environ.setdefault("ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
os.environ.setdefault("ADMIN_EMAIL", "admin@example.com")
os.environ.setdefault("ADMIN_PASSWORD", "admin-password")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from models import base, db, User  # noqa: E402
from main import app  # noqa: E402
from auth_routes import generate_token  # noqa: E402
from config import hash_password  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    base.metadata.drop_all(db)
    base.metadata.create_all(db)
    yield


@pytest.fixture
def session():
    s = sessionmaker(bind=db)()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def make_user(session, *, name="user", email="user@example.com", password="pass1234", admin=False):
    user = User(name=name, email=email, password=hash_password(password), admin=admin)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def auth_header(user_id: int) -> dict:
    return {"Authorization": f"Bearer {generate_token(user_id)}"}


def write_headers(user_id: int, key: str | None = None) -> dict:
    return {**auth_header(user_id), "Idempotency-Key": key or uuid.uuid4().hex}


def with_new_key(headers: dict) -> dict:
    return {**headers, "Idempotency-Key": uuid.uuid4().hex}
