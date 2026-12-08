import os

import bcrypt
from dotenv import load_dotenv
from fastapi.security import OAuth2PasswordBearer

load_dotenv()


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


SECRET_KEY = _require_env("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM", "HS256")

_expire_minutes = os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES")
if _expire_minutes is None or not _expire_minutes.isdigit() or int(_expire_minutes) <= 0:
    raise RuntimeError(
        "ACCESS_TOKEN_EXPIRE_MINUTES must be a positive integer (set it in .env)"
    )
ACCESS_TOKEN_EXPIRE_MINUTES = int(_expire_minutes)

ADMIN_EMAIL = os.getenv("ADMIN_EMAIL")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login-form")


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    # decode('utf-8') converte bytes para string para salvar no banco de dados
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(
        plain_password.encode("utf-8"),
        hashed_password.encode("utf-8"),
    )
