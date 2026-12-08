import os

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    create_engine,
)
from sqlalchemy.orm import declarative_base

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./banco.db")

# conexão com o banco de dados
# no SQLite, "timeout" faz a escrita concorrente esperar o lock em vez de falhar com "database is locked"
db = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 30} if DATABASE_URL.startswith("sqlite") else {},
)

# base para criar as tabelas
base = declarative_base()

#criar as tabelas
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

#metadados das tabelas
metadata = base.metadata