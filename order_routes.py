from fastapi import APIRouter, Depends, HTTPException

from dependencies import (
    get_db,
    get_current_user,
    verify_token,
    get_current_admin
)

from schemas import OrderItemCreate
from models import Order, OrderItem, User

order_route = APIRouter(
    prefix="/orders",
    tags=["orders"],
    dependencies=[Depends(verify_token)]
)


def recalcular_pedido(session, order):
    session.flush()
    itens = session.query(OrderItem).filter(OrderItem.order_id == order.id).all()
    order.quantity = sum(i.quantity for i in itens)
    order.price = round(sum(i.price * i.quantity for i in itens), 2)


def verificar_pedido_aberto(order):
    if order.status != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Order is {order.status}"
        )


@order_route.get("/all")
async def get_orders(
    session=Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    orders = session.query(Order).all()

    return {
        "message": "Orders",
        "orders": orders
    }


@order_route.post("/order")
async def create_order(
    session=Depends(get_db),
    user: User = Depends(get_current_user)
):
    new_order = Order(
        user_id=user.id,
        quantity=0,
        price=0,
        status="pending"
    )

    session.add(new_order)
    session.commit()
    session.refresh(new_order)

    return {
        "message": "Order created",
        "order": new_order
    }


@order_route.post("/order/cancel/{order_id}")
async def cancel_order(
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

    verificar_pedido_aberto(order)

    order.status = "cancelled"

    session.commit()
    session.refresh(order)

    return {
        "message": "Order cancelled",
        "order": order
    }


@order_route.post("/order/add_item/{order_id}")
async def add_item_to_order(
    order_id: int,
    item: OrderItemCreate,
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

    verificar_pedido_aberto(order)

    order_item = OrderItem(
        order_id=order_id,
        user_id=user.id,
        product=item.product,
        quantity=item.quantity,
        price=item.price
    )

    session.add(order_item)
    recalcular_pedido(session, order)

    session.commit()

    session.refresh(order_item)
    session.refresh(order)

    return {
        "message": "Item added to order",
        "order_item": order_item,
        "order": order
    }


@order_route.post("/order/remove_item/{order_id}/{item_id}")
async def remove_item_from_order(
    order_id: int,
    item_id: int,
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

    verificar_pedido_aberto(order)

    order_item = session.query(OrderItem).filter(
        OrderItem.id == item_id,
        OrderItem.order_id == order_id
    ).first()

    if not order_item:
        raise HTTPException(
            status_code=404,
            detail="Order item not found"
        )

    session.delete(order_item)
    recalcular_pedido(session, order)

    session.commit()

    return {
        "message": "Item removed from order",
        "quantity_item_ordered": len(
            session.query(OrderItem).filter(
                OrderItem.order_id == order_id
            ).all()
        )
    }


@order_route.post("/order/finish/{order_id}")
async def finish_order(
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

    verificar_pedido_aberto(order)

    order.status = "completed"

    session.commit()
    session.refresh(order)

    return {
        "message": "Order completed",
        "order": order
    }


@order_route.get("/order/{order_id}")
async def get_order(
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
async def get_orders_by_user(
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