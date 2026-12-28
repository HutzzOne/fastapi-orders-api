from models import Order, Product
from tests.conftest import auth_header, make_user, write_headers


def test_full_order_flow(client, session):
    admin = make_user(session, name="admin", email="admin2@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com", admin=False)

    # admin creates product
    p = client.post(
        "/products/",
        json={"name": "Camiseta", "price": 59.9, "stock": 10},
        headers=auth_header(admin.id),
    )
    assert p.status_code == 200
    product_id = p.json()["product"]["id"]

    # user creates order
    order = client.post("/orders/order", headers=write_headers(user.id)).json()["order"]
    order_id = order["id"]

    # adds item
    add = client.post(
        f"/orders/order/add_item/{order_id}",
        json={"product_id": product_id, "quantity": 2},
        headers=write_headers(user.id),
    )
    assert add.status_code == 200
    body = add.json()
    assert body["order"]["quantity"] == 2
    assert body["order"]["price"] == 119.8

    # finishes
    finish = client.post(f"/orders/order/finish/{order_id}", headers=write_headers(user.id))
    assert finish.status_code == 200
    assert finish.json()["order"]["status"] == "completed"

    session.expire_all()
    assert session.get(Product, product_id).stock == 8
    assert session.get(Order, order_id).status == "completed"


def test_cannot_add_item_to_completed_order(client, session):
    admin = make_user(session, name="admin", email="admin2@example.com", admin=True)
    user = make_user(session, name="buyer", email="buyer@example.com", admin=False)

    product_id = client.post(
        "/products/",
        json={"name": "Camiseta", "price": 50.0, "stock": 10},
        headers=auth_header(admin.id),
    ).json()["product"]["id"]
    order_id = client.post("/orders/order", headers=write_headers(user.id)).json()["order"]["id"]
    client.post(
        f"/orders/order/add_item/{order_id}",
        json={"product_id": product_id, "quantity": 1},
        headers=write_headers(user.id),
    )
    client.post(f"/orders/order/finish/{order_id}", headers=write_headers(user.id))

    r = client.post(
        f"/orders/order/add_item/{order_id}",
        json={"product_id": product_id, "quantity": 1},
        headers=write_headers(user.id),
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Order is completed"
