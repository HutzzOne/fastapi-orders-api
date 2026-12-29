import asyncio
import os
import uuid

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

import dependencies
import models
from config import hash_password
from main import app
from models import Order, OrderItem, Product, User, base
from tests.conftest import auth_header

PG_URL = os.getenv("POSTGRES_TEST_URL")

pytestmark = pytest.mark.postgres

if not PG_URL:
    pytest.skip("set POSTGRES_TEST_URL to run PostgreSQL integration tests", allow_module_level=True)


def make_user(session, *, name, email, admin=False):
    user = User(name=name, email=email, password=hash_password("pass1234"), admin=admin)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def write_headers(user_id: int, key: str | None = None) -> dict:
    return {**auth_header(user_id), "Idempotency-Key": key or uuid.uuid4().hex}


def reset_schema(engine):
    # alembic_version is outside base.metadata, so drop_all alone would leave
    # Alembic thinking the migrations are already applied on the next test.
    base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))


@pytest.fixture
def pg_engine(monkeypatch):
    # The schema comes from Alembic migrations, not create_all, so these tests
    # verify that the migrations work on PostgreSQL too.
    engine = models.create_db_engine(PG_URL)
    monkeypatch.setattr(models, "db", engine)
    monkeypatch.setattr(dependencies, "db", engine)
    monkeypatch.setenv("DATABASE_URL", PG_URL)

    reset_schema(engine)
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", PG_URL.replace("%", "%%"))
    command.upgrade(cfg, "head")

    yield engine

    reset_schema(engine)
    engine.dispose()


@pytest.fixture
def pg_session(pg_engine):
    session = sessionmaker(bind=pg_engine)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def pg_client(pg_engine):
    with TestClient(app) as client:
        yield client


def test_postgres_full_order_flow(pg_client, pg_session):
    admin = make_user(pg_session, name="admin", email="admin@example.com", admin=True)
    user = make_user(pg_session, name="buyer", email="buyer@example.com")
    product = pg_client.post(
        "/products/",
        json={"name": "Camiseta", "price": 50.0, "stock": 10},
        headers=write_headers(admin.id),
    ).json()["product"]

    order = pg_client.post("/orders/order", headers=write_headers(user.id)).json()["order"]
    added = pg_client.post(
        f"/orders/order/add_item/{order['id']}",
        json={"product_id": product["id"], "quantity": 2},
        headers=write_headers(user.id),
    )
    assert added.status_code == 200
    assert added.json()["order"]["price"] == 100.0

    finished = pg_client.post(
        f"/orders/order/finish/{order['id']}",
        headers=write_headers(user.id),
    )
    assert finished.status_code == 200
    assert finished.json()["order"]["status"] == "completed"

    pg_session.expire_all()
    assert pg_session.get(Product, product["id"]).stock == 8


def test_postgres_uses_tuned_connection_pool(pg_engine):
    assert isinstance(pg_engine.pool, QueuePool)
    assert pg_engine.pool.size() == 5
    assert pg_engine.pool._max_overflow == 10
    with pg_engine.connect() as conn:
        assert "PostgreSQL" in conn.execute(text("SELECT version()")).scalar()


def test_postgres_migrations_create_performance_indexes(pg_engine):
    with pg_engine.connect() as conn:
        names = set(conn.execute(text("SELECT indexname FROM pg_indexes")).scalars())

    assert {"ix_orders_user_status", "ix_order_items_product_id", "uq_idempotency_user_key"} <= names


def test_postgres_concurrent_reservations_of_last_item(pg_engine, pg_session):
    users = [
        make_user(pg_session, name=f"buyer{i}", email=f"buyer{i}@example.com")
        for i in range(20)
    ]
    product = Product(name="Last item", price=10.0, stock=1)
    pg_session.add(product)
    orders = [Order(user_id=u.id, quantity=0, price=0) for u in users]
    pg_session.add_all(orders)
    pg_session.commit()
    pg_session.refresh(product)
    for order in orders:
        pg_session.refresh(order)

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            responses = await asyncio.gather(*[
                client.post(
                    f"/orders/order/add_item/{order.id}",
                    json={"product_id": product.id, "quantity": 1},
                    headers=write_headers(user.id),
                )
                for user, order in zip(users, orders)
            ])
            return [r.status_code for r in responses]

    status = asyncio.run(scenario())
    assert status.count(200) == 1
    assert status.count(409) == 19

    pg_session.expire_all()
    assert pg_session.get(Product, product.id).stock == 0
    assert pg_session.query(OrderItem).filter(OrderItem.product_id == product.id).count() == 1


def test_postgres_concurrent_same_idempotency_key(pg_engine, pg_session):
    user = make_user(pg_session, name="buyer", email="buyer@example.com")
    product = Product(name="Camiseta", price=50.0, stock=10)
    order = Order(user_id=user.id, quantity=0, price=0)
    pg_session.add_all([product, order])
    pg_session.commit()
    pg_session.refresh(product)
    pg_session.refresh(order)

    key = uuid.uuid4().hex

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await asyncio.gather(*[
                client.post(
                    f"/orders/order/add_item/{order.id}",
                    json={"product_id": product.id, "quantity": 3},
                    headers=write_headers(user.id, key),
                )
                for _ in range(20)
            ])

    responses = asyncio.run(scenario())
    assert all(r.status_code == 200 for r in responses)
    assert all(r.json() == responses[0].json() for r in responses)

    pg_session.expire_all()
    assert pg_session.get(Product, product.id).stock == 7
    assert pg_session.query(OrderItem).filter(OrderItem.order_id == order.id).count() == 1
