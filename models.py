from sqlalchemy import Column, Integer, String, Boolean, Float, ForeignKey
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base

# conexão com o banco de dados
db = create_engine("sqlite:///./banco.db")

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
        

class OrderItem(base):
    __tablename__ = "order_items"
    id = Column(Integer, primary_key=True, autoincrement=True, index=True, nullable=False)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False)
    price = Column(Float, nullable=False)
    
    def __init__(self, order_id, user_id, product, quantity, price):
        self.order_id = order_id
        self.user_id = user_id
        self.product = product
        self.quantity = quantity
        self.price = price

#metadados das tabelas
metadata = base.metadata