import asyncio

import httpx

from main import app
from auth_routes import generate_token
from models import Order, OrderItem, Product, User
from tests.conftest import with_new_key

N_REQUESTS = 20


def create_users(session, n):
    users = [User(name=f"user{i}", email=f"user{i}@example.com", password="x") for i in range(n)]
    session.add_all(users)
    session.commit()
    return [{"Authorization": f"Bearer {generate_token(u.id)}"} for u in users]


def create_product(session, stock):
    product = Product(name="Last item", price=10.0, stock=stock)
    session.add(product)
    session.commit()
    return product.id


async def create_order_with_item(client, headers, product_id, quantity=1):
    order = (await client.post("/orders/order", headers=with_new_key(headers))).json()["order"]
    r = await client.post(
        f"/orders/order/add_item/{order['id']}",
        json={"product_id": product_id, "quantity": quantity},
        headers=with_new_key(headers),
    )
    assert r.status_code == 200, r.text
    return order["id"]


async def reserve_and_finish_concurrently(calls):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        orders = [
            (await client.post("/orders/order", headers=with_new_key(h))).json()["order"]["id"]
            for h, _ in calls["orders"]
        ]
        additions = await asyncio.gather(*[
            client.post(
                f"/orders/order/add_item/{order_id}",
                json={"product_id": pid, "quantity": 1},
                headers=with_new_key(h),
            )
            for (h, pid), order_id in zip(calls["orders"], orders)
        ])
        winners = [
            (order_id, h)
            for (h, _), order_id, r in zip(calls["orders"], orders, additions)
            if r.status_code == 200
        ]
        finishes = await asyncio.gather(*[
            client.post(f"/orders/order/finish/{order_id}", headers=with_new_key(h))
            for order_id, h in winners
        ])
    return [r.status_code for r in additions], [r.status_code for r in finishes]


def test_20_orders_competing_for_last_item(session):
    headers = create_users(session, N_REQUESTS)
    product_id = create_product(session, stock=1)

    add_status, finish_status = asyncio.run(reserve_and_finish_concurrently(
        {"orders": [(h, product_id) for h in headers]}
    ))

    assert add_status.count(200) == 1
    assert add_status.count(409) == N_REQUESTS - 1
    assert finish_status == [200]
    session.expire_all()
    assert session.get(Product, product_id).stock == 0
    assert session.query(Order).filter(Order.status == "completed").count() == 1
    assert session.query(Order).filter(Order.status == "pending").count() == N_REQUESTS - 1


def test_partial_stock_never_goes_negative(session):
    headers = create_users(session, N_REQUESTS)
    product_id = create_product(session, stock=5)

    add_status, finish_status = asyncio.run(reserve_and_finish_concurrently(
        {"orders": [(h, product_id) for h in headers]}
    ))

    assert add_status.count(200) == 5
    assert add_status.count(409) == N_REQUESTS - 5
    assert finish_status.count(200) == 5
    session.expire_all()
    assert session.get(Product, product_id).stock == 0


def test_same_order_finished_repeatedly_reserves_stock_once(session):
    headers = create_users(session, 1)[0]
    product_id = create_product(session, stock=10)

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            order_id = await create_order_with_item(client, headers, product_id, quantity=3)
            responses = await asyncio.gather(*[
                client.post(f"/orders/order/finish/{order_id}", headers=with_new_key(headers))
                for _ in range(N_REQUESTS)
            ])
        return [r.status_code for r in responses]

    status = asyncio.run(scenario())

    assert status.count(200) == 1
    session.expire_all()
    assert session.get(Product, product_id).stock == 7


def test_adding_items_during_finish_keeps_stock_consistent(session):
    headers = create_users(session, 1)[0]
    product_id = create_product(session, stock=100)

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            order_id = await create_order_with_item(client, headers, product_id)
            add = [
                client.post(
                    f"/orders/order/add_item/{order_id}",
                    json={"product_id": product_id, "quantity": 1},
                    headers=with_new_key(headers),
                )
                for _ in range(N_REQUESTS)
            ]
            finish = client.post(f"/orders/order/finish/{order_id}", headers=with_new_key(headers))
            responses = await asyncio.gather(*add[:10], finish, *add[10:])
            return order_id, responses[10].status_code

    order_id, finish_status = asyncio.run(scenario())

    assert finish_status == 200
    session.expire_all()
    items = session.query(OrderItem).filter(OrderItem.order_id == order_id).all()
    assert session.get(Product, product_id).stock == 100 - sum(i.quantity for i in items)
    assert session.get(Order, order_id).quantity == sum(i.quantity for i in items)


def test_adding_and_removing_items_concurrently_keeps_totals(session):
    headers = create_users(session, 1)[0]
    product_id = create_product(session, stock=100)

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            order_id = await create_order_with_item(client, headers, product_id)
            for _ in range(N_REQUESTS - 1):
                await client.post(
                    f"/orders/order/add_item/{order_id}",
                    json={"product_id": product_id, "quantity": 1},
                    headers=with_new_key(headers),
                )
            item_ids = [i.id for i in session.query(OrderItem).filter(OrderItem.order_id == order_id)]
            await asyncio.gather(*[
                call
                for item_id in item_ids
                for call in (
                    client.post(
                        f"/orders/order/remove_item/{order_id}/{item_id}",
                        headers=with_new_key(headers),
                    ),
                    client.post(
                        f"/orders/order/add_item/{order_id}",
                        json={"product_id": product_id, "quantity": 1},
                        headers=with_new_key(headers),
                    ),
                )
            ])
            return order_id

    order_id = asyncio.run(scenario())

    session.expire_all()
    items = session.query(OrderItem).filter(OrderItem.order_id == order_id).all()
    order = session.get(Order, order_id)
    assert order.quantity == sum(i.quantity for i in items)
    assert order.price == round(sum(i.price * i.quantity for i in items), 2)
