from pydantic import BaseModel
from typing import Optional


class UserCreate(BaseModel):
    name: str
    email: str
    password: str

    class Config:
        from_attributes = True


class LoginRequest(BaseModel):
    email: str
    password: str

    class Config:
        from_attributes = True


class RefreshTokenRequest(BaseModel):
    token: str

    class Config:
        from_attributes = True


class OrderItemCreate(BaseModel):
    product: str
    quantity: int
    price: float

    class Config:
        from_attributes = True