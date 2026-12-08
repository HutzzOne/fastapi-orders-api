from fastapi import APIRouter, Depends, HTTPException

from dependencies import get_current_admin, get_db, verify_token
from models import Product, User
from schemas import ProductCreate, ProductStockUpdate

product_route = APIRouter(
    prefix="/products",
    tags=["products"],
    dependencies=[Depends(verify_token)]
)


@product_route.post("/")
async def create_product(
    product: ProductCreate,
    session=Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    if session.query(Product).filter(Product.name == product.name).first():
        raise HTTPException(status_code=400, detail="Product already exists")

    new_product = Product(name=product.name, price=product.price, stock=product.stock)
    session.add(new_product)
    session.commit()
    session.refresh(new_product)

    return {
        "message": "Product created",
        "product": new_product
    }


@product_route.get("/")
async def list_products(session=Depends(get_db)):
    return {
        "products": session.query(Product).all()
    }


@product_route.get("/{product_id}")
async def get_product(product_id: int, session=Depends(get_db)):
    product = session.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"product": product}


@product_route.patch("/{product_id}/stock")
async def update_product_stock(
    product_id: int,
    body: ProductStockUpdate,
    session=Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    product = session.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    product.stock = body.stock
    session.commit()
    session.refresh(product)

    return {
        "message": "Stock updated",
        "product": product
    }
