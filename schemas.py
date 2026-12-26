from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)

# bcrypt only considers the first 72 bytes of the password
BCRYPT_MAX_PASSWORD_BYTES = 72

Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
]


def _ensure_password_within_bcrypt_limit(value: str) -> str:
    if len(value.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
        raise ValueError(
            f"Password must be at most {BCRYPT_MAX_PASSWORD_BYTES} bytes when UTF-8 encoded"
        )
    return value


class UserCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: Name
    email: EmailStr
    password: str = Field(min_length=8, max_length=BCRYPT_MAX_PASSWORD_BYTES)

    @field_validator("password")
    @classmethod
    def password_within_bcrypt_limit(cls, value: str) -> str:
        return _ensure_password_within_bcrypt_limit(value)


class LoginRequest(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: EmailStr
    password: str = Field(min_length=1, max_length=BCRYPT_MAX_PASSWORD_BYTES)

    @field_validator("password")
    @classmethod
    def password_within_bcrypt_limit(cls, value: str) -> str:
        return _ensure_password_within_bcrypt_limit(value)


class RefreshTokenRequest(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    token: str


class ProductCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    price: float = Field(gt=0, allow_inf_nan=False)
    stock: int = Field(ge=0)


class ProductStockUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    stock: int = Field(ge=0)


class OrderItemCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: int
    quantity: int = Field(gt=0)


class RegisterResponse(BaseModel):
    message: str


class TokenResponse(BaseModel):
    message: str
    token: str
    refresh_token: str


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    quantity: int
    price: float
    status: str


class CreateOrderResponse(BaseModel):
    message: str
    order: OrderOut