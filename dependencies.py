from models import db
from sqlalchemy.orm import sessionmaker, Session
from fastapi import Depends
from jose import jwt, JWTError
from main import SECRET_KEY, ALGORITHM, oauth2_scheme
from fastapi import HTTPException

def get_db():
    Session = sessionmaker(bind=db)
    session = Session()
    try:
        yield session
    finally:
        session.close()

def verify_token(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")
    return payload
    
from models import db, User

def get_current_user(payload: dict = Depends(verify_token), session=Depends(get_db)):
    user = session.query(User).filter(User.id == int(payload["sub"])).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user         


def get_current_admin(user: User = Depends(get_current_user)):
    if not user.admin:
        raise HTTPException(status_code=403, detail="User is not an admin")
    return user
