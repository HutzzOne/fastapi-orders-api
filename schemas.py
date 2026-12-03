from pydantic import BaseModel, Field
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


class ProductCreate(BaseModel):
    name: str
    price: float = Field(gt=0, allow_inf_nan=False)
    stock: int = Field(ge=0)

    class Config:
        from_attributes = True


class ProductStockUpdate(BaseModel):
    stock: int = Field(ge=0)

    class Config:
        from_attributes = True


class OrderItemCreate(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)

    class Config:
        from_attributes = True