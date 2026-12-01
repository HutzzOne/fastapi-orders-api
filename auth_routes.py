from fastapi import APIRouter, Depends, HTTPException
from models import User
from dependencies import get_db
from main import hash_password, verify_password, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES, SECRET_KEY, ADMIN_EMAIL, ADMIN_PASSWORD
from schemas import UserCreate, LoginRequest, RefreshTokenRequest
from datetime import datetime, timedelta, timezone
import jwt
from fastapi.security import OAuth2PasswordRequestForm

auth_route = APIRouter(prefix="/auth", tags=["auth"])

from datetime import datetime, timedelta, timezone


def generate_token(
    user_id: int, expires_delta: timedelta | None = None, token_type: str = "access") -> str:

  delta = (
      expires_delta
      if expires_delta is not None
      else timedelta(minutes=int(ACCESS_TOKEN_EXPIRE_MINUTES))
  )
  expiration = datetime.now(timezone.utc) + delta
  payload = {
      "sub": str(user_id),
      "exp": expiration,
      "type": token_type,
  }
  return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)



def authenticateUser(email: str, password: str, session):
    user = session.query(User).filter(User.email == email).first()
    if user:
        verified = verify_password(password, user.password)
        if verified:
            return user
    return None

@auth_route.get("/")
async def get_auth():
    """
    Essa é a rota de autenticação
    """
    return {"message": "Auth"}

@auth_route.post("/register")
async def register(user: UserCreate, session=Depends(get_db)):
    existing_user = session.query(User).filter(User.email == user.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="User already exists")

    encrypted_password = hash_password(user.password)

    is_admin = bool(
        ADMIN_EMAIL and ADMIN_PASSWORD
        and user.email == ADMIN_EMAIL
        and user.password == ADMIN_PASSWORD
    )

    new_user = User(
        email=user.email,
        password=encrypted_password,
        name=user.name,
        admin=is_admin,
    )
    session.add(new_user)
    session.commit()
    return {"message": "User created"}

@auth_route.post("/login")
async def login(login: LoginRequest, session=Depends(get_db)):
    authenticated_user = authenticateUser(login.email, login.password, session)
    if authenticated_user:
        token = generate_token(authenticated_user.id)
        refresh_token = generate_token(authenticated_user.id, timedelta(days=7), "refresh")
        return {"message": "User logged in", "token": token, "refresh_token": refresh_token}
    else:
        raise HTTPException(status_code=400, detail="Invalid credentials")

@auth_route.post("/login-form")
async def login_form(login: OAuth2PasswordRequestForm = Depends(), session=Depends(get_db)):
    authenticated_user = authenticateUser(login.username, login.password, session)
    if authenticated_user:
        token = generate_token(authenticated_user.id)
        return {"access_token": token, "token_type": "bearer"}
    else:
        raise HTTPException(status_code=400, detail="Invalid credentials")

@auth_route.post("/refresh")
async def refresh_token(body: RefreshTokenRequest):
    try:
        payload = jwt.decode(body.token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid token type")

    new_token = generate_token(int(payload["sub"]))
    return {"message": "Token refreshed", "token": new_token}

@auth_route.post("/admin")
async def admin():
    if ADMIN_EMAIL and ADMIN_PASSWORD:
        return {"message": "Admin credentials configured"}
    else:
        raise HTTPException(status_code=400, detail="Admin credentials not configured")
