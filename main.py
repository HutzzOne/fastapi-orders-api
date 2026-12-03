from fastapi import FastAPI
import os
import bcrypt  
from fastapi.security import OAuth2PasswordBearer
from dotenv import load_dotenv
load_dotenv()


SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES"))
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login-form")
app = FastAPI()

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    # O .decode('utf-8') converte de bytes para string para salvar fácil no banco de dados
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(
        plain_password.encode('utf-8'), 
        hashed_password.encode('utf-8')
    )
    
from order_routes import order_route
from auth_routes import auth_route
from product_routes import product_route

app.include_router(order_route)
app.include_router(auth_route)
app.include_router(product_route)

@app.get("/")
def read_root():
    return {"Hello": "World"}
    # u# uvicorn main:app --reload

