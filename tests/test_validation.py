import pytest

from models import User

VALID_USER = {"name": "Ana", "email": "ana@example.com", "password": "secret123"}


@pytest.mark.parametrize(
    "email",
    ["not-an-email", "ana@", "@example.com", "ana example@example.com", ""],
)
def test_register_rejects_invalid_email(client, email):
    r = client.post("/auth/register", json={**VALID_USER, "email": email})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"][-1] == "email"


@pytest.mark.parametrize("name", ["", "   ", "a" * 101])
def test_register_rejects_invalid_name(client, name):
    r = client.post("/auth/register", json={**VALID_USER, "name": name})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"][-1] == "name"


def test_register_trims_name_whitespace(client, session):
    r = client.post("/auth/register", json={**VALID_USER, "name": "  Ana  "})
    assert r.status_code == 200
    assert session.query(User).filter(User.email == VALID_USER["email"]).one().name == "Ana"


@pytest.mark.parametrize("password", ["", "1234567"])
def test_register_rejects_short_password(client, password):
    r = client.post("/auth/register", json={**VALID_USER, "password": password})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"][-1] == "password"


def test_register_rejects_password_over_72_chars(client):
    r = client.post("/auth/register", json={**VALID_USER, "password": "a" * 73})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"][-1] == "password"


def test_register_rejects_multibyte_password_over_72_bytes(client):
    # 40 caracteres, mas 80 bytes em UTF-8: o limite do bcrypt é em bytes
    r = client.post("/auth/register", json={**VALID_USER, "password": "é" * 40})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"][-1] == "password"
    assert "72 bytes" in r.json()["detail"][0]["msg"]


def test_register_accepts_minimum_password_and_login(client):
    payload = {**VALID_USER, "password": "12345678"}
    assert client.post("/auth/register", json=payload).status_code == 200
    r = client.post("/auth/login", json={"email": payload["email"], "password": payload["password"]})
    assert r.status_code == 200


def test_register_and_login_accept_password_at_72_byte_limit(client):
    password = "a" * 72
    assert client.post("/auth/register", json={**VALID_USER, "password": password}).status_code == 200
    r = client.post("/auth/login", json={"email": VALID_USER["email"], "password": password})
    assert r.status_code == 200


def test_login_rejects_invalid_email(client):
    r = client.post("/auth/login", json={"email": "not-an-email", "password": "secret123"})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"][-1] == "email"


def test_login_rejects_password_over_72_bytes(client):
    r = client.post("/auth/login", json={"email": VALID_USER["email"], "password": "é" * 40})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"][-1] == "password"
