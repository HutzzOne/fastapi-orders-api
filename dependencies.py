import jwt
from fastapi import Depends, HTTPException
from sqlalchemy.orm import sessionmaker

from config import ALGORITHM, SECRET_KEY, oauth2_scheme
from models import User, db


def get_db():
    Session = sessionmaker(bind=db)
    session = Session()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def verify_token(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError as err:
        raise HTTPException(status_code=401, detail="Invalid token") from err

    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")
    return payload


def get_current_user(payload: dict = Depends(verify_token), session=Depends(get_db)):
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as err:
        raise HTTPException(status_code=401, detail="Invalid token") from err

    user = session.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def get_current_admin(user: User = Depends(get_current_user)):
    if not user.admin:
        raise HTTPException(status_code=403, detail="User is not an admin")
    return user
