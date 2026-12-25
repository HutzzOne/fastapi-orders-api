import asyncio

import httpx

from main import app
from models import Order, OrderItem, Product, User
from tests.conftest import auth_header, make_user


def _criar_usuarios(session, n):
    usuarios = [
        User(name=f"user{i}", email=f"user{i}@example.com", password="x")
        for i in range(n)
    ]
    session.add_all(usuarios)
    session.commit()
    return usuarios


def _criar_produto(client, admin, *, name="Camiseta", price=50.0, stock=10):
    r = client.post(
        "/products/",
        json={"name": name, "price": price, "stock": stock},
        headers=auth_header(admin.id),
    )
    assert r.status_code == 200
    return r.json()["product"]["id"]


def _criar_pedido(client, user):
    return client.post("/orders/order", headers=auth_header(user.id)).json()["order"]["id"]


def _adicionar_item(client, user, order_id, product_id, quantity):
    return client.post(
        f"/orders/order/add_item/{order_id}",
        json={"product_id": product_id, "quantity": quantity},
        headers=auth_header(user.id),
    )


async def _finalizar(order_id, headers):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post(f"/orders/order/finish/{order_id}", headers=headers)
    return r.status_code


def test_adicionar_item_reserva_estoque_antes_de_finalizar(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = _criar_produto(client, admin, stock=10)
    order_id = _criar_pedido(client, user)

    add = _adicionar_item(client, user, order_id, product_id, 2)
    assert add.status_code == 200
    session.expire_all()
    assert session.get(Product, product_id).stock == 8

    finish = client.post(f"/orders/order/finish/{order_id}", headers=auth_header(user.id))
    assert finish.status_code == 200
    session.expire_all()
    assert session.get(Product, product_id).stock == 8


def test_remover_item_devolve_estoque_reservado(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = _criar_produto(client, admin, stock=10)
    order_id = _criar_pedido(client, user)

    item_id = _adicionar_item(client, user, order_id, product_id, 3).json()["order_item"]["id"]
    session.expire_all()
    assert session.get(Product, product_id).stock == 7

    remove = client.post(
        f"/orders/order/remove_item/{order_id}/{item_id}",
        headers=auth_header(user.id),
    )
    assert remove.status_code == 200
    session.expire_all()
    assert session.get(Product, product_id).stock == 10
    order = session.get(Order, order_id)
    assert order.quantity == 0
    assert order.price == 0


def test_cancelar_pedido_devolve_todos_os_itens_reservados(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_a = _criar_produto(client, admin, name="A", stock=10)
    product_b = _criar_produto(client, admin, name="B", stock=5)
    order_id = _criar_pedido(client, user)

    assert _adicionar_item(client, user, order_id, product_a, 2).status_code == 200
    assert _adicionar_item(client, user, order_id, product_b, 3).status_code == 200
    session.expire_all()
    assert session.get(Product, product_a).stock == 8
    assert session.get(Product, product_b).stock == 2

    cancel = client.post(f"/orders/order/cancel/{order_id}", headers=auth_header(user.id))
    assert cancel.status_code == 200
    session.expire_all()
    assert session.get(Order, order_id).status == "cancelled"
    assert session.get(Product, product_a).stock == 10
    assert session.get(Product, product_b).stock == 5


def test_adicionar_item_sem_estoque_suficiente_falha_sem_reservar(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = _criar_produto(client, admin, stock=1)
    order_id = _criar_pedido(client, user)

    r = _adicionar_item(client, user, order_id, product_id, 2)
    assert r.status_code == 409
    session.expire_all()
    assert session.get(Product, product_id).stock == 1
    assert session.query(OrderItem).filter(OrderItem.order_id == order_id).count() == 0
    assert session.get(Order, order_id).quantity == 0
    assert session.get(Order, order_id).price == 0


def test_reservas_concorrentes_nao_estouram_estoque(session):
    headers = [auth_header(u.id) for u in _criar_usuarios(session, 20)]
    product = Product(name="Último item", price=10.0, stock=1)
    session.add(product)
    session.commit()
    pid = product.id

    async def cenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            pedidos = [
                (await client.post("/orders/order", headers=h)).json()["order"]["id"]
                for h in headers
            ]
            respostas = await asyncio.gather(*[
                client.post(
                    f"/orders/order/add_item/{order_id}",
                    json={"product_id": pid, "quantity": 1},
                    headers=h,
                )
                for order_id, h in zip(pedidos, headers)
            ])
            return pedidos, [r.status_code for r in respostas]

    pedidos, status = asyncio.run(cenario())
    assert status.count(200) == 1
    assert status.count(409) == 19
    session.expire_all()
    assert session.get(Product, pid).stock == 0

    vencedor = status.index(200)
    finish = asyncio.run(_finalizar(pedidos[vencedor], headers[vencedor]))
    assert finish == 200
    session.expire_all()
    assert session.get(Product, pid).stock == 0
    assert session.query(Order).filter(Order.status == "completed").count() == 1


def test_cancelar_e_finalizar_concorrentemente_mantem_estoque(session):
    user = _criar_usuarios(session, 1)[0]
    product = Product(name="Camiseta", price=50.0, stock=10)
    session.add(product)
    session.commit()
    pid = product.id
    headers = auth_header(user.id)

    async def cenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            order_id = (await client.post("/orders/order", headers=headers)).json()["order"]["id"]
            add = await client.post(
                f"/orders/order/add_item/{order_id}",
                json={"product_id": pid, "quantity": 3},
                headers=headers,
            )
            assert add.status_code == 200
            respostas = await asyncio.gather(
                client.post(f"/orders/order/cancel/{order_id}", headers=headers),
                client.post(f"/orders/order/finish/{order_id}", headers=headers),
            )
            return order_id, [r.status_code for r in respostas]

    order_id, status = asyncio.run(cenario())
    assert status.count(200) == 1
    assert all(s in (400, 409) for s in status if s != 200)
    session.expire_all()
    estoque = session.get(Product, pid).stock
    if session.get(Order, order_id).status == "completed":
        assert estoque == 7
    else:
        assert session.get(Order, order_id).status == "cancelled"
        assert estoque == 10
