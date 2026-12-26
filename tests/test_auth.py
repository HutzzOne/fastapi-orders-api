from models import User


def test_register_creates_user(client, session):
    r = client.post("/auth/register", json={"name": "Ana", "email": "ana@example.com", "password": "secret123"})
    assert r.status_code == 200
    assert session.query(User).filter(User.email == "ana@example.com").one().name == "Ana"


def test_register_duplicate_email_fails(client):
    payload = {"name": "Ana", "email": "ana@example.com", "password": "secret123"}
    assert client.post("/auth/register", json=payload).status_code == 200
    r = client.post("/auth/register", json=payload)
    assert r.status_code == 400
    assert r.json()["detail"] == "User already exists"


def test_login_returns_access_and_refresh_tokens(client):
    client.post("/auth/register", json={"name": "Ana", "email": "ana@example.com", "password": "secret123"})
    r = client.post("/auth/login", json={"email": "ana@example.com", "password": "secret123"})
    assert r.status_code == 200
    body = r.json()
    assert "token" in body
    assert "refresh_token" in body


def test_login_invalid_credentials(client):
    client.post("/auth/register", json={"name": "Ana", "email": "ana@example.com", "password": "secret123"})
    r = client.post("/auth/login", json={"email": "ana@example.com", "password": "wrong"})
    assert r.status_code == 400
    assert r.json()["detail"] == "Invalid credentials"


def test_refresh_returns_new_access_token(client):
    client.post("/auth/register", json={"name": "Ana", "email": "ana@example.com", "password": "secret123"})
    login = client.post("/auth/login", json={"email": "ana@example.com", "password": "secret123"}).json()
    r = client.post("/auth/refresh", json={"token": login["refresh_token"]})
    assert r.status_code == 200
    assert "token" in r.json()


def test_refresh_rejects_access_token(client):
    client.post("/auth/register", json={"name": "Ana", "email": "ana@example.com", "password": "secret123"})
    login = client.post("/auth/login", json={"email": "ana@example.com", "password": "secret123"}).json()
    r = client.post("/auth/refresh", json={"token": login["token"]})
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid token type"


def test_refresh_rejects_invalid_token(client):
    r = client.post("/auth/refresh", json={"token": "not-a-token"})
    assert r.status_code == 401


def test_refresh_token_is_not_accepted_as_access_token(client):
    client.post("/auth/register", json={"name": "Ana", "email": "ana@example.com", "password": "secret123"})
    login = client.post("/auth/login", json={"email": "ana@example.com", "password": "secret123"}).json()
    # use the refresh token as a bearer on a protected route
    r = client.get("/products/", headers={"Authorization": f"Bearer {login['refresh_token']}"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid token type"


def test_me_returns_authenticated_user(client):
    client.post("/auth/register", json={"name": "Ana", "email": "ana@example.com", "password": "secret123"})
    login = client.post("/auth/login", json={"email": "ana@example.com", "password": "secret123"}).json()
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {login['token']}"})
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "Ana"
    assert body["email"] == "ana@example.com"
    assert body["admin"] is False
    assert "password" not in body


def test_me_requires_authentication(client):
    r = client.get("/auth/me")
    assert r.status_code == 401
