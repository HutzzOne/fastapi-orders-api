from fastapi import FastAPI

from auth_routes import auth_route
from order_routes import order_route
from product_routes import product_route

app = FastAPI(title="FastAPI Orders API", version="1.0.0")

app.include_router(order_route)
app.include_router(auth_route)
app.include_router(product_route)


@app.get("/")
def read_root():
    return {"status": "ok"}


@app.get("/health")
def health():
    return {"status": "ok"}

