import asyncio
import uuid

import httpx

from main import app
from models import Order, OrderItem, Product
from tests.conftest import auth_header, make_user


def new_key():
    return uuid.uuid4().hex


def write_headers(user_id, key=None):
    return {**auth_header(user_id), "Idempotency-Key": key or new_key()}


def create_product(client, admin_id, *, stock=10):
    r = client.post(
        "/products/",
        json={"name": "Camiseta", "price": 50.0, "stock": stock},
        headers=auth_header(admin_id),
    )
    assert r.status_code == 200
    return r.json()["product"]["id"]


def create_order(client, user_id, key=None):
    r = client.post("/orders/order", headers=write_headers(user_id, key))
    assert r.status_code == 200
    return r.json()["order"]["id"]


def add_item(client, user_id, order_id, product_id, quantity, key=None):
    return client.post(
        f"/orders/order/add_item/{order_id}",
        json={"product_id": product_id, "quantity": quantity},
        headers=write_headers(user_id, key),
    )


def test_idempotency_key_is_required_on_order_writes(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = create_product(client, admin.id)
    order_id = create_order(client, user.id)
    item_id = add_item(client, user.id, order_id, product_id, 1).json()["order_item"]["id"]

    routes = [
        ("/orders/order", None),
        (f"/orders/order/add_item/{order_id}", {"product_id": product_id, "quantity": 1}),
        (f"/orders/order/remove_item/{order_id}/{item_id}", None),
        (f"/orders/order/finish/{order_id}", None),
        (f"/orders/order/cancel/{order_id}", None),
    ]
    for path, payload in routes:
        r = client.post(path, json=payload, headers=auth_header(user.id))
        assert r.status_code == 422, path
        assert r.json()["detail"] == "Idempotency-Key header is required"


def test_add_item_retry_with_same_key_reserves_stock_once(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = create_product(client, admin.id, stock=10)
    order_id = create_order(client, user.id)
    key = new_key()

    first = add_item(client, user.id, order_id, product_id, 2, key)
    retry = add_item(client, user.id, order_id, product_id, 2, key)

    assert first.status_code == 200
    assert retry.status_code == 200
    assert retry.json() == first.json()
    session.expire_all()
    assert session.query(OrderItem).filter(OrderItem.order_id == order_id).count() == 1
    assert session.get(Product, product_id).stock == 8


def test_concurrent_add_item_with_same_key_reserves_once(session):
    user = make_user(session, name="buyer", email="buyer@example.com")
    product = Product(name="Camiseta", price=50.0, stock=10)
    session.add(product)
    session.commit()
    product_id = product.id
    headers = write_headers(user.id)

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            order_id = (await client.post("/orders/order", headers=write_headers(user.id))).json()["order"]["id"]
            responses = await asyncio.gather(*[
                client.post(
                    f"/orders/order/add_item/{order_id}",
                    json={"product_id": product_id, "quantity": 3},
                    headers=headers,
                )
                for _ in range(20)
            ])
            return order_id, responses

    order_id, responses = asyncio.run(scenario())

    assert all(r.status_code == 200 for r in responses)
    assert all(r.json() == responses[0].json() for r in responses)
    session.expire_all()
    assert session.query(OrderItem).filter(OrderItem.order_id == order_id).count() == 1
    assert session.get(Product, product_id).stock == 7


def test_same_key_with_different_payload_returns_conflict(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = create_product(client, admin.id, stock=10)
    order_id = create_order(client, user.id)
    key = new_key()

    assert add_item(client, user.id, order_id, product_id, 2, key).status_code == 200
    conflict = add_item(client, user.id, order_id, product_id, 3, key)

    assert conflict.status_code == 409
    assert conflict.json()["detail"] == "Idempotency key already used with a different request"
    session.expire_all()
    assert session.get(Product, product_id).stock == 8


def test_same_key_on_different_route_returns_conflict(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = create_product(client, admin.id, stock=10)
    key = new_key()

    order_id = create_order(client, user.id, key)
    conflict = add_item(client, user.id, order_id, product_id, 1, key)

    assert conflict.status_code == 409
    assert conflict.json()["detail"] == "Idempotency key already used with a different request"


def test_idempotency_keys_are_isolated_per_user(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user_a = make_user(session, name="a", email="a@example.com")
    user_b = make_user(session, name="b", email="b@example.com")
    create_product(client, admin.id, stock=10)
    key = new_key()

    order_a = create_order(client, user_a.id, key)
    order_b = create_order(client, user_b.id, key)

    assert order_a != order_b
    assert session.query(Order).count() == 2


def test_failed_request_does_not_consume_key(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = create_product(client, admin.id, stock=1)
    order_id = create_order(client, user.id)
    key = new_key()

    failed = add_item(client, user.id, order_id, product_id, 2, key)
    assert failed.status_code == 409
    assert failed.json()["detail"] == "Insufficient stock"

    r = client.patch(
        f"/products/{product_id}/stock",
        json={"stock": 3},
        headers=auth_header(admin.id),
    )
    assert r.status_code == 200
    retry = add_item(client, user.id, order_id, product_id, 2, key)
    assert retry.status_code == 200
    session.expire_all()
    assert session.get(Product, product_id).stock == 1


def test_retry_create_order_returns_same_order(client, session):
    user = make_user(session, name="buyer", email="buyer@example.com")
    key = new_key()

    first = client.post("/orders/order", headers=write_headers(user.id, key))
    retry = client.post("/orders/order", headers=write_headers(user.id, key))

    assert first.status_code == 200
    assert retry.status_code == 200
    assert retry.json() == first.json()
    assert session.query(Order).count() == 1


def test_retry_finish_returns_same_response(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = create_product(client, admin.id)
    order_id = create_order(client, user.id)
    assert add_item(client, user.id, order_id, product_id, 2).status_code == 200
    key = new_key()

    first = client.post(f"/orders/order/finish/{order_id}", headers=write_headers(user.id, key))
    retry = client.post(f"/orders/order/finish/{order_id}", headers=write_headers(user.id, key))

    assert first.status_code == 200
    assert retry.status_code == 200
    assert retry.json() == first.json()
    session.expire_all()
    assert session.get(Order, order_id).status == "completed"


def test_retry_cancel_does_not_release_stock_twice(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = create_product(client, admin.id, stock=10)
    order_id = create_order(client, user.id)
    assert add_item(client, user.id, order_id, product_id, 3).status_code == 200
    key = new_key()

    first = client.post(f"/orders/order/cancel/{order_id}", headers=write_headers(user.id, key))
    retry = client.post(f"/orders/order/cancel/{order_id}", headers=write_headers(user.id, key))

    assert first.status_code == 200
    assert retry.status_code == 200
    assert retry.json() == first.json()
    session.expire_all()
    assert session.get(Product, product_id).stock == 10


def test_retry_remove_item_does_not_release_stock_twice(client, session):
    admin = make_user(session, name="admin", email="admin@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com")
    product_id = create_product(client, admin.id, stock=10)
    order_id = create_order(client, user.id)
    item_id = add_item(client, user.id, order_id, product_id, 3).json()["order_item"]["id"]
    key = new_key()

    first = client.post(
        f"/orders/order/remove_item/{order_id}/{item_id}", headers=write_headers(user.id, key)
    )
    retry = client.post(
        f"/orders/order/remove_item/{order_id}/{item_id}", headers=write_headers(user.id, key)
    )

    assert first.status_code == 200
    assert retry.status_code == 200
    assert retry.json() == first.json()
    session.expire_all()
    assert session.get(Product, product_id).stock == 10
