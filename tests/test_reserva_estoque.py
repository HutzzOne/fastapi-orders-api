import asyncio

import httpx

from main import app
from models import Order, OrderItem, Product, User
from tests.conftest import auth_header, make_user, with_new_key, write_headers


def _create_users(session, n):
    users = [
        User(name=f"user{i}", email=f"user{i}@example.com", password="x")
        for i in range(n)
    ]
    session.add_all(users)
    session.commit()
    return users


def _create_product(client, admin, *, name="Camiseta", price=50.0, stock=10):
    r = client.post(
        "/products/",
        json={"name": name, "price": price, "stock": stock},
        headers=auth_header(admin.id),
    )
    assert r.status_code == 200
    return r.json()["product"]["id"]


def _create_order(client, user):
    return client.post("/orders/order", headers=write_headers(user.id)).json()["order"]["id"]


def _add_item(client, user, order_id, product_id, quantity):
    return client.post(
        f"/orders/order/add_item/{order_id}",
        json={"product_id": product_id, "quantity": quantity},
        headers=write_headers(user.id),
    )


async def _finish(order_id, headers):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post(f"/orders/order/finish/{order_id}", headers=headers)
    return r.status_code


def test_adding_item_reserves_stock_before_finish(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = _create_product(client, admin, stock=10)
    order_id = _create_order(client, user)

    add = _add_item(client, user, order_id, product_id, 2)
    assert add.status_code == 200
    session.expire_all()
    assert session.get(Product, product_id).stock == 8

    finish = client.post(f"/orders/order/finish/{order_id}", headers=write_headers(user.id))
    assert finish.status_code == 200
    session.expire_all()
    assert session.get(Product, product_id).stock == 8


def test_removing_item_releases_reserved_stock(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = _create_product(client, admin, stock=10)
    order_id = _create_order(client, user)

    item_id = _add_item(client, user, order_id, product_id, 3).json()["order_item"]["id"]
    session.expire_all()
    assert session.get(Product, product_id).stock == 7

    remove = client.post(
        f"/orders/order/remove_item/{order_id}/{item_id}",
        headers=write_headers(user.id),
    )
    assert remove.status_code == 200
    session.expire_all()
    assert session.get(Product, product_id).stock == 10
    order = session.get(Order, order_id)
    assert order.quantity == 0
    assert order.price == 0


def test_canceling_order_releases_all_reserved_items(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_a = _create_product(client, admin, name="A", stock=10)
    product_b = _create_product(client, admin, name="B", stock=5)
    order_id = _create_order(client, user)

    assert _add_item(client, user, order_id, product_a, 2).status_code == 200
    assert _add_item(client, user, order_id, product_b, 3).status_code == 200
    session.expire_all()
    assert session.get(Product, product_a).stock == 8
    assert session.get(Product, product_b).stock == 2

    cancel = client.post(f"/orders/order/cancel/{order_id}", headers=write_headers(user.id))
    assert cancel.status_code == 200
    session.expire_all()
    assert session.get(Order, order_id).status == "cancelled"
    assert session.get(Product, product_a).stock == 10
    assert session.get(Product, product_b).stock == 5


def test_adding_item_without_enough_stock_fails_without_reserving(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = _create_product(client, admin, stock=1)
    order_id = _create_order(client, user)

    r = _add_item(client, user, order_id, product_id, 2)
    assert r.status_code == 409
    session.expire_all()
    assert session.get(Product, product_id).stock == 1
    assert session.query(OrderItem).filter(OrderItem.order_id == order_id).count() == 0
    assert session.get(Order, order_id).quantity == 0
    assert session.get(Order, order_id).price == 0


def test_concurrent_reservations_never_oversell_stock(session):
    headers = [auth_header(u.id) for u in _create_users(session, 20)]
    product = Product(name="Last item", price=10.0, stock=1)
    session.add(product)
    session.commit()
    pid = product.id

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            orders = [
                (await client.post("/orders/order", headers=with_new_key(h))).json()["order"]["id"]
                for h in headers
            ]
            responses = await asyncio.gather(*[
                client.post(
                    f"/orders/order/add_item/{order_id}",
                    json={"product_id": pid, "quantity": 1},
                    headers=with_new_key(h),
                )
                for order_id, h in zip(orders, headers)
            ])
            return orders, [r.status_code for r in responses]

    orders, status = asyncio.run(scenario())
    assert status.count(200) == 1
    assert status.count(409) == 19
    session.expire_all()
    assert session.get(Product, pid).stock == 0

    winner = status.index(200)
    finish = asyncio.run(_finish(orders[winner], with_new_key(headers[winner])))
    assert finish == 200
    session.expire_all()
    assert session.get(Product, pid).stock == 0
    assert session.query(Order).filter(Order.status == "completed").count() == 1


def test_concurrent_cancel_and_finish_keeps_stock_consistent(session):
    user = _create_users(session, 1)[0]
    product = Product(name="Camiseta", price=50.0, stock=10)
    session.add(product)
    session.commit()
    pid = product.id
    headers = auth_header(user.id)

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            order_id = (await client.post("/orders/order", headers=with_new_key(headers))).json()["order"]["id"]
            add = await client.post(
                f"/orders/order/add_item/{order_id}",
                json={"product_id": pid, "quantity": 3},
                headers=with_new_key(headers),
            )
            assert add.status_code == 200
            responses = await asyncio.gather(
                client.post(f"/orders/order/cancel/{order_id}", headers=with_new_key(headers)),
                client.post(f"/orders/order/finish/{order_id}", headers=with_new_key(headers)),
            )
            return order_id, [r.status_code for r in responses]

    order_id, status = asyncio.run(scenario())
    assert status.count(200) == 1
    assert all(s in (400, 409) for s in status if s != 200)
    session.expire_all()
    stock = session.get(Product, pid).stock
    if session.get(Order, order_id).status == "completed":
        assert stock == 7
    else:
        assert session.get(Order, order_id).status == "cancelled"
        assert stock == 10
