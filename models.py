import os

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import declarative_base

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./banco.db")


def create_db_engine(url: str):
    if url.startswith("sqlite"):
        # "timeout" makes concurrent writes wait for the lock instead of failing with "database is locked"
        return create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
    # PostgreSQL (and other servers): bound QueuePool so many concurrent
    # requests share a limited number of connections instead of opening one per request.
    return create_engine(
        url,
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        pool_pre_ping=True,
    )


db = create_db_engine(DATABASE_URL)

# base class for declarative models
base = declarative_base()

# table models
class User(base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, autoincrement=True, index=True, nullable=False)
    name = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password = Column(String, nullable=False)
    admin = Column(Boolean, default=False)

    def __init__(self, name, email, password, admin=False):
        self.name = name
        self.email = email
        self.password = password
        self.admin = admin

class Order(base):
    STATUSES = [
        ("pending", "Pending"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled")
    ]
    __tablename__ = "orders"
    __table_args__ = (Index("ix_orders_user_status", "user_id", "status"),)
    id = Column(Integer, primary_key=True, autoincrement=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    price = Column(Float, nullable=False)
    status = Column(String, nullable=False, default="pending")
    
    def __init__(self, user_id, quantity, price, status="pending"):
        self.user_id = user_id
        self.quantity = quantity
        self.price = price
        self.status = status
    def calculate_total(self):
        return self.quantity * self.price
        

class Product(base):
    __tablename__ = "products"
    __table_args__ = (CheckConstraint("stock >= 0", name="ck_products_stock_non_negative"),)
    id = Column(Integer, primary_key=True, autoincrement=True, index=True, nullable=False)
    name = Column(String, unique=True, index=True, nullable=False)
    price = Column(Float, nullable=False)
    stock = Column(Integer, nullable=False, default=0)

    def __init__(self, name, price, stock=0):
        self.name = name
        self.price = price
        self.stock = stock


class OrderItem(base):
    __tablename__ = "order_items"
    __table_args__ = (Index("ix_order_items_product_id", "product_id"),)
    id = Column(Integer, primary_key=True, autoincrement=True, index=True, nullable=False)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    product = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False)
    price = Column(Float, nullable=False)
    
    def __init__(self, order_id, user_id, product, quantity, price, product_id=None):
        self.order_id = order_id
        self.user_id = user_id
        self.product_id = product_id
        self.product = product
        self.quantity = quantity
        self.price = price


class IdempotencyRecord(base):
    __tablename__ = "idempotency_records"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_idempotency_user_key"),)
    id = Column(Integer, primary_key=True, autoincrement=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    key = Column(String(255), nullable=False)
    scope = Column(String(64), nullable=False)
    status_code = Column(Integer, nullable=False)
    response_body = Column(Text, nullable=False)

    def __init__(self, user_id, key, scope, status_code, response_body):
        self.user_id = user_id
        self.key = key
        self.scope = scope
        self.status_code = status_code
        self.response_body = response_body


# table metadata
metadata = base.metadata