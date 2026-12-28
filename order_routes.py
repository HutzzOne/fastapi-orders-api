from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import update

from dependencies import get_current_admin, get_current_user, get_db, verify_token
from idempotency import Idempotency, require_idempotency_key
from models import Order, OrderItem, Product, User
from schemas import CreateOrderResponse, OrderItemCreate

order_route = APIRouter(
    prefix="/orders",
    tags=["orders"],
    dependencies=[Depends(verify_token)]
)


def recalculate_order(session, order):
    session.flush()
    items = session.query(OrderItem).filter(OrderItem.order_id == order.id).all()
    order.quantity = sum(i.quantity for i in items)
    order.price = round(sum(i.price * i.quantity for i in items), 2)


def set_status_if_pending(session, order_id, new_status):
    # Conditional UPDATE: under concurrent requests, only one can move the order out of "pending"
    result = session.execute(
        update(Order)
        .where(Order.id == order_id, Order.status == "pending")
        .values(status=new_status)
    )
    if result.rowcount == 0:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Order is no longer pending"
        )


def lock_pending_order(session, order):
    # Lock the order row (and check status) before changing items, so it
    # cannot race with an in-progress finish; then reload the order under
    # the lock to recalculate totals from the current state
    set_status_if_pending(session, order.id, "pending")
    session.refresh(order)


def reserve_stock(session, product_id, quantity):
    # Atomic reservation: the DB only decrements if enough stock remains
    result = session.execute(
        update(Product)
        .where(Product.id == product_id, Product.stock >= quantity)
        .values(stock=Product.stock - quantity)
    )
    if result.rowcount == 0:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Insufficient stock"
        )


def release_stock(session, product_id, quantity):
    session.execute(
        update(Product)
        .where(Product.id == product_id)
        .values(stock=Product.stock + quantity)
    )


def release_order_stock(session, order_id):
    items = (
        session.query(OrderItem.product_id, OrderItem.quantity)
        .filter(OrderItem.order_id == order_id, OrderItem.product_id.isnot(None))
        .all()
    )
    for product_id, quantity in items:
        release_stock(session, product_id, quantity)


def ensure_order_is_open(order):
    if order.status != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Order is {order.status}"
        )


@order_route.get("/all")
def get_orders(
    session=Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    orders = session.query(Order).all()

    return {
        "message": "Orders",
        "orders": orders
    }

@order_route.post("/order", response_model=CreateOrderResponse)
def create_order(
    request: Request,
    session=Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str = Depends(require_idempotency_key),
):
    idem = Idempotency(session, user.id, idempotency_key, request)
    replay = idem.start()
    if replay is not None:
        return replay

    new_order = Order(
        user_id=user.id,
        quantity=0,
        price=0,
        status="pending"
    )

    session.add(new_order)
    session.flush()
    session.refresh(new_order)

    return idem.finish({
        "message": "Order created",
        "order": new_order
    })


@order_route.post("/order/cancel/{order_id}")
def cancel_order(
    order_id: int,
    request: Request,
    session=Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str = Depends(require_idempotency_key),
):
    idem = Idempotency(session, user.id, idempotency_key, request)
    replay = idem.start()
    if replay is not None:
        return replay

    order = session.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if not user.admin and user.id != order.user_id:
        raise HTTPException(
            status_code=403,
            detail="User is not authorized"
        )

    ensure_order_is_open(order)

    set_status_if_pending(session, order_id, "cancelled")
    release_order_stock(session, order_id)

    session.flush()
    session.refresh(order)

    return idem.finish({
        "message": "Order cancelled",
        "order": order
    })


@order_route.post("/order/add_item/{order_id}")
def add_item_to_order(
    order_id: int,
    item: OrderItemCreate,
    request: Request,
    session=Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str = Depends(require_idempotency_key),
):
    idem = Idempotency(session, user.id, idempotency_key, request, payload=item.model_dump_json())
    replay = idem.start()
    if replay is not None:
        return replay

    order = session.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if not user.admin and user.id != order.user_id:
        raise HTTPException(
            status_code=403,
            detail="User is not authorized"
        )

    ensure_order_is_open(order)

    product = session.query(Product).filter(
        Product.id == item.product_id
    ).first()

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    lock_pending_order(session, order)
    reserve_stock(session, product.id, item.quantity)

    order_item = OrderItem(
        order_id=order_id,
        user_id=user.id,
        product_id=product.id,
        product=product.name,
        quantity=item.quantity,
        price=product.price
    )

    session.add(order_item)
    recalculate_order(session, order)

    session.flush()
    session.refresh(order_item)
    session.refresh(order)

    return idem.finish({
        "message": "Item added to order",
        "order_item": order_item,
        "order": order
    })


@order_route.post("/order/remove_item/{order_id}/{item_id}")
def remove_item_from_order(
    order_id: int,
    item_id: int,
    request: Request,
    session=Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str = Depends(require_idempotency_key),
):
    idem = Idempotency(session, user.id, idempotency_key, request)
    replay = idem.start()
    if replay is not None:
        return replay

    order = session.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if not user.admin and user.id != order.user_id:
        raise HTTPException(
            status_code=403,
            detail="User is not authorized"
        )

    ensure_order_is_open(order)

    order_item = session.query(OrderItem).filter(
        OrderItem.id == item_id,
        OrderItem.order_id == order_id
    ).first()

    if not order_item:
        raise HTTPException(
            status_code=404,
            detail="Order item not found"
        )

    lock_pending_order(session, order)
    if order_item.product_id is not None:
        release_stock(session, order_item.product_id, order_item.quantity)
    session.delete(order_item)
    recalculate_order(session, order)

    return idem.finish({
        "message": "Item removed from order",
        "quantity_item_ordered": len(
            session.query(OrderItem).filter(
                OrderItem.order_id == order_id
            ).all()
        )
    })


# Sync route: FastAPI runs it in a threadpool, so concurrent requests
# really contend on the DB without blocking the event loop
@order_route.post("/order/finish/{order_id}")
def finish_order(
    order_id: int,
    request: Request,
    session=Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str = Depends(require_idempotency_key),
):
    idem = Idempotency(session, user.id, idempotency_key, request)
    replay = idem.start()
    if replay is not None:
        return replay

    order = session.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if not user.admin and user.id != order.user_id:
        raise HTTPException(
            status_code=403,
            detail="User is not authorized"
        )

    ensure_order_is_open(order)

    # Stock was already reserved in add_item; finishing only confirms the order
    set_status_if_pending(session, order_id, "completed")

    session.flush()
    session.refresh(order)

    return idem.finish({
        "message": "Order completed",
        "order": order
    })


@order_route.get("/order/{order_id}")
def get_order(
    order_id: int,
    session=Depends(get_db),
    user: User = Depends(get_current_user)
):
    order = session.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if not user.admin and user.id != order.user_id:
        raise HTTPException(
            status_code=403,
            detail="User is not authorized"
        )

    return {
        "quantity_item_ordered": session.query(OrderItem)
        .filter(OrderItem.order_id == order_id)
        .count(),
        "order": order
    }


@order_route.get("/order_user/{user_id}")
def get_orders_by_user(
    user_id: int,
    session=Depends(get_db),
    user: User = Depends(get_current_user)
):
    if not user.admin and user.id != user_id:
        raise HTTPException(
            status_code=403,
            detail="User is not authorized"
        )

    orders = session.query(Order).filter(
        Order.user_id == user_id
    ).all()

    return {
        "orders": orders
    }