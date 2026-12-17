from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: str
    password: str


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
