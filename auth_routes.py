from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm

from config import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    ALGORITHM,
    SECRET_KEY,
    hash_password,
    verify_password,
)
from dependencies import get_current_user, get_db
from models import User
from schemas import (
    LoginRequest,
    RefreshTokenRequest,
    RegisterResponse,
    TokenResponse,
    UserCreate,
)

auth_route = APIRouter(prefix="/auth", tags=["auth"])


def generate_token(
    user_id: int,
    expires_delta: timedelta | None = None,
    token_type: str = "access",
) -> str:
    delta = expires_delta if expires_delta is not None else timedelta(minutes=int(ACCESS_TOKEN_EXPIRE_MINUTES))
    expiration = datetime.now(timezone.utc) + delta
    payload = {
        "sub": str(user_id),
        "exp": expiration,
        "type": token_type,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def authenticate_user(email: str, password: str, session):
    user = session.query(User).filter(User.email == email).first()
    if user and verify_password(password, user.password):
        return user
    return None


@auth_route.get("/")
async def get_auth():
    """Rota de verificação do módulo de autenticação."""
    return {"message": "Auth"}

@auth_route.post("/register", response_model=RegisterResponse)
async def register(user: UserCreate, session=Depends(get_db)):
    existing_user = session.query(User).filter(User.email == user.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="User already exists")

    encrypted_password = hash_password(user.password)

    is_admin = bool(
        ADMIN_EMAIL
        and ADMIN_PASSWORD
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


@auth_route.post("/login", response_model=TokenResponse)
async def login(login: LoginRequest, session=Depends(get_db)):
    authenticated_user = authenticate_user(login.email, login.password, session)
    if not authenticated_user:
        raise HTTPException(status_code=400, detail="Invalid credentials")

    token = generate_token(authenticated_user.id)
    refresh_token = generate_token(authenticated_user.id, timedelta(days=7), "refresh")
    return {"message": "User logged in", "token": token, "refresh_token": refresh_token}


@auth_route.post("/login-form")
async def login_form(login: OAuth2PasswordRequestForm = Depends(), session=Depends(get_db)):
    authenticated_user = authenticate_user(login.username, login.password, session)
    if not authenticated_user:
        raise HTTPException(status_code=400, detail="Invalid credentials")

    token = generate_token(authenticated_user.id)
    return {"access_token": token, "token_type": "bearer"}


@auth_route.post("/refresh")
async def refresh_token(body: RefreshTokenRequest):
    try:
        payload = jwt.decode(body.token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError as err:
        raise HTTPException(status_code=401, detail="Invalid token") from err

    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid token type")

    new_token = generate_token(int(payload["sub"]))
    return {"message": "Token refreshed", "token": new_token}


@auth_route.get("/me")
async def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "admin": user.admin,
    }
