from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import update

from dependencies import get_current_admin, get_current_user, get_db, verify_token
from models import Order, OrderItem, Product, User
from schemas import CreateOrderResponse, OrderItemCreate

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


def mudar_status_se_pendente(session, order_id, novo_status):
    # UPDATE condicional: entre requisições simultâneas, só uma consegue tirar o pedido de "pending"
    result = session.execute(
        update(Order)
        .where(Order.id == order_id, Order.status == "pending")
        .values(status=novo_status)
    )
    if result.rowcount == 0:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Order is no longer pending"
        )


def travar_pedido_pendente(session, order):
    # trava a linha do pedido (e confere o status) antes de alterar itens,
    # para não concorrer com uma finalização em andamento; depois relê o pedido
    # já com o lock, para recalcular os totais a partir do estado atual
    mudar_status_se_pendente(session, order.id, "pending")
    session.refresh(order)


def reservar_estoque(session, product_id, quantidade):
    # reserva atômica: o banco só decrementa se ainda houver estoque suficiente
    result = session.execute(
        update(Product)
        .where(Product.id == product_id, Product.stock >= quantidade)
        .values(stock=Product.stock - quantidade)
    )
    if result.rowcount == 0:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Insufficient stock"
        )


def liberar_estoque(session, product_id, quantidade):
    session.execute(
        update(Product)
        .where(Product.id == product_id)
        .values(stock=Product.stock + quantidade)
    )


def liberar_estoque_do_pedido(session, order_id):
    itens = (
        session.query(OrderItem.product_id, OrderItem.quantity)
        .filter(OrderItem.order_id == order_id, OrderItem.product_id.isnot(None))
        .all()
    )
    for product_id, quantidade in itens:
        liberar_estoque(session, product_id, quantidade)


def verificar_pedido_aberto(order):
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
def cancel_order(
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

    mudar_status_se_pendente(session, order_id, "cancelled")
    liberar_estoque_do_pedido(session, order_id)

    session.commit()
    session.refresh(order)

    return {
        "message": "Order cancelled",
        "order": order
    }


@order_route.post("/order/add_item/{order_id}")
def add_item_to_order(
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

    product = session.query(Product).filter(
        Product.id == item.product_id
    ).first()

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    travar_pedido_pendente(session, order)
    reservar_estoque(session, product.id, item.quantity)

    order_item = OrderItem(
        order_id=order_id,
        user_id=user.id,
        product_id=product.id,
        product=product.name,
        quantity=item.quantity,
        price=product.price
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
def remove_item_from_order(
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

    travar_pedido_pendente(session, order)
    if order_item.product_id is not None:
        liberar_estoque(session, order_item.product_id, order_item.quantity)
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


# rota síncrona: o FastAPI roda em threadpool, então requisições simultâneas
# realmente concorrem no banco (e não bloqueiam o event loop)
@order_route.post("/order/finish/{order_id}")
def finish_order(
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

    # o estoque já foi reservado no add_item; finalizar só confirma o pedido
    mudar_status_se_pendente(session, order_id, "completed")

    session.commit()
    session.refresh(order)

    return {
        "message": "Order completed",
        "order": order
    }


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