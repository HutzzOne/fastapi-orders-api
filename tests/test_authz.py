from models import Product
from tests.conftest import auth_header, make_user, write_headers


def test_protected_route_requires_token(client):
    r = client.get("/products/")
    assert r.status_code == 401


def test_user_cannot_access_other_users_order(client, session):
    owner = make_user(session, name="owner", email="owner@example.com")
    other = make_user(session, name="other", email="other@example.com")

    order = client.post("/orders/order", headers=write_headers(owner.id)).json()["order"]

    r = client.get(f"/orders/order/{order['id']}", headers=auth_header(other.id))
    assert r.status_code == 403
    assert r.json()["detail"] == "User is not authorized"


def test_user_cannot_cancel_other_users_order(client, session):
    owner = make_user(session, name="owner", email="owner@example.com")
    other = make_user(session, name="other", email="other@example.com")

    order = client.post("/orders/order", headers=write_headers(owner.id)).json()["order"]

    r = client.post(f"/orders/order/cancel/{order['id']}", headers=write_headers(other.id))
    assert r.status_code == 403


def test_orders_all_requires_admin(client, session):
    user = make_user(session, name="user", email="user@example.com", admin=False)
    r = client.get("/orders/all", headers=auth_header(user.id))
    assert r.status_code == 403
    assert r.json()["detail"] == "User is not an admin"


def test_orders_all_allowed_for_admin(client, session):
    admin = make_user(session, name="admin", email="admin2@example.com", admin=True)
    r = client.get("/orders/all", headers=auth_header(admin.id))
    assert r.status_code == 200
    assert "orders" in r.json()


def test_create_product_requires_admin(client, session):
    user = make_user(session, name="user", email="user@example.com", admin=False)
    r = client.post(
        "/products/",
        json={"name": "Camiseta", "price": 59.9, "stock": 10},
        headers=auth_header(user.id),
    )
    assert r.status_code == 403


def test_admin_can_create_product(client, session):
    admin = make_user(session, name="admin", email="admin2@example.com", admin=True)
    r = client.post(
        "/products/",
        json={"name": "Camiseta", "price": 59.9, "stock": 10},
        headers=auth_header(admin.id),
    )
    assert r.status_code == 200
    assert session.query(Product).filter(Product.name == "Camiseta").one().stock == 10
