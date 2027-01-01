# FastAPI Orders API

![CI](https://github.com/HutzzOne/fastapi-orders-api/actions/workflows/ci.yml/badge.svg)

REST orders API built with **FastAPI**, **SQLAlchemy**, and **Alembic**. Users sign up, authenticate with JWT, and manage their own orders (create, add/remove items, finish/cancel). Administrators can create products and view all orders.

> **Technical highlight:** inventory control is concurrency-safe. When items are added, the API reserves stock with `UPDATE ... WHERE stock >= quantity` (atomic decrement in the database), returns it when items are removed or the order is cancelled, and uses a conditional status `UPDATE` (`WHERE status = 'pending'`) to ensure the order changes state only once — all within the same transaction, with `CHECK (stock >= 0)` on the table. The behavior is covered by tests that fire simultaneous requests: [tests/test_estoque_concorrencia.py](tests/test_estoque_concorrencia.py) and [tests/test_reserva_estoque.py](tests/test_reserva_estoque.py).
>
> **Idempotency:** every order write route requires the `Idempotency-Key` header. The key is stored in the same transaction as the operation (unique constraint per user + key), so retries after a timeout or simultaneous requests with the same key return the original response without reserving stock twice. If the key is reused with a different payload or route, the API returns `409`; if the operation fails, the transaction rolls back and the key remains available. See [tests/test_idempotency.py](tests/test_idempotency.py).
>
> **Real PostgreSQL:** the API runs on SQLite in development and on **PostgreSQL 16** with Docker Compose, with a sized connection pool (`pool_size=5`, `max_overflow=10`, `pool_timeout=30`, `pool_pre_ping=True`) and indexes for order/item queries (`ix_orders_user_status`, `ix_order_items_product_id`). The same concurrency and idempotency suites run against PostgreSQL in CI: [tests/test_postgres.py](tests/test_postgres.py).

## Stack

- Python 3.12+ (compatible with 3.10+)
- FastAPI + Uvicorn
- SQLAlchemy 2 (ORM) + SQLite (dev) / PostgreSQL 16 (Docker and production) with `psycopg` 3
- Alembic (migrations)
- JWT (access + refresh token) with PyJWT
- bcrypt for password hashing
- pytest + httpx (tests, including concurrency)
- k6 (load testing)
- Ruff (lint)
- Docker / Docker Compose
- GitHub Actions (CI)

## Features

- Sign-up and login (JSON and OAuth2 form for the Swagger **Authorize** button)
- Input validation on sign-up and login: valid email, required name (up to 100 characters after trimming) and password from 8 to 72 bytes (bcrypt limit)
- Short-lived access token and 7-day refresh token, with distinct `type` claims (refresh tokens are not accepted as access tokens)
- Authenticated user profile endpoint (`GET /auth/me`)
- Admin user defined by environment variables during sign-up
- Each user can only access their own orders (admins can access all orders)
- Product CRUD with stock control (creation/stock adjustment restricted to admins)
- Order total and item count are always recalculated from the stored items
- Finished or cancelled orders cannot be modified
- Atomic stock reservation when adding items, with stock returned on removal/cancellation (no negative stock even with simultaneous requests)
- Idempotency on order write routes via `Idempotency-Key` (retries and concurrent duplicates do not change stock twice)
- PostgreSQL support with a connection pool and query indexes created by migrations
- Startup configuration validation (fails fast if required variables are missing/invalid)
- Health check endpoint (`GET /health`)
- Automated tests (auth, authorization, order flow and stock concurrency)
- k6 load test for the `add_item` route with success and latency thresholds
- Lint with Ruff and a GitHub Actions CI pipeline (tests + load smoke test)
- Local execution with Docker Compose

## Running locally

```bash
git clone <repository-url>
cd fastapi-orders-api

python -m venv venv
# Windows: venv\Scripts\activate
# Linux/macOS: source venv/bin/activate

pip install -r requirements.txt

cp .env.example .env      # Windows: copy .env.example .env
# edit .env and set SECRET_KEY (a long random value)

alembic upgrade head
uvicorn main:app --reload
```

The API starts at `http://127.0.0.1:8000` and interactive documentation is available at `http://127.0.0.1:8000/docs`. By default it uses `sqlite:///./banco.db`; to use PostgreSQL locally, set `DATABASE_URL=postgresql+psycopg://orders:orders@127.0.0.1:5432/orders` in `.env` (or start the database with `docker compose up db`).

## Running with Docker (API + PostgreSQL)

Prerequisite: Docker Desktop running.

```bash
cp .env.example .env      # set SECRET_KEY
docker compose up --build
```

Docker Compose starts **PostgreSQL 16** with a `healthcheck` (`pg_isready`) and a `pgdata` volume, and only starts the API after the database accepts connections. The API applies migrations (`alembic upgrade head`) on boot and is available at `http://127.0.0.1:8000/docs`, connected to `postgresql+psycopg://orders:orders@db:5432/orders`.

To start only the database (and run the API locally with `DATABASE_URL` pointing to `127.0.0.1:5432`):

```bash
docker compose up db
```

To stop without deleting data:

```bash
docker compose down
```

## Environment variables

| Variable | Required | Description |
| --- | --- | --- |
| `SECRET_KEY` | yes | Key used to sign JWT tokens (use a long random value) |
| `ALGORITHM` | no | JWT algorithm (default: `HS256`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | yes | Access token lifetime, in minutes |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | no | Credentials that grant admin access during sign-up |
| `DATABASE_URL` | no | Database URL (default: `sqlite:///./banco.db`; in Compose: `postgresql+psycopg://orders:orders@db:5432/orders`) |
| `POSTGRES_TEST_URL` | no | URL of a real PostgreSQL database for the `pytest -m postgres` suite (e.g. `postgresql+psycopg://orders:orders@127.0.0.1:5432/orders`) |

## Quick flow (example)

1. **Sign up** — `POST /auth/register`
2. **Log in** — `POST /auth/login` (returns `token` and `refresh_token`)
3. **Get profile** — `GET /auth/me` (with Bearer token)
4. **Authorize in Swagger** with `token` (Bearer)
5. **Create a product** (admin) — `POST /products/` with `{"name": "T-shirt", "price": 59.9, "stock": 10}`
6. **Create an order** — `POST /orders/order` with the `Idempotency-Key: <uuid>` header
7. **Add an item** — `POST /orders/order/add_item/{order_id}` with `{"product_id": 1, "quantity": 2}` and a new `Idempotency-Key` (reserves stock)
8. **Finish the order** — `POST /orders/order/finish/{order_id}` with a new `Idempotency-Key` (confirms the order without decrementing stock again)

Use a unique value (for example, a UUID) per operation. After a timeout, resend the same request with the same key to receive the original response without duplicating the effect.

To create the admin user, sign up at `/auth/register` using the `ADMIN_EMAIL` and `ADMIN_PASSWORD` defined in `.env`.

## Endpoints

### Auth (`/auth`)

| Method | Route | Description |
| --- | --- | --- |
| POST | `/auth/register` | Register a user |
| POST | `/auth/login` | Login via JSON; returns access and refresh tokens |
| POST | `/auth/login-form` | Login via OAuth2 form (used by Swagger) |
| POST | `/auth/refresh` | Issue a new access token from a refresh token |
| GET | `/auth/me` | Return the authenticated user's data |

### Orders (`/orders`) — token required

| Method | Route | Description |
| --- | --- | --- |
| POST | `/orders/order` | Create an empty order for the logged-in user |
| POST | `/orders/order/add_item/{order_id}` | Add an item to the order |
| POST | `/orders/order/remove_item/{order_id}/{item_id}` | Remove an item from the order |
| POST | `/orders/order/finish/{order_id}` | Finish the order |
| POST | `/orders/order/cancel/{order_id}` | Cancel the order |
| GET | `/orders/order/{order_id}` | Order details |
| GET | `/orders/order_user/{user_id}` | Orders for a user |
| GET | `/orders/all` | All orders (admin only) |

All order `POST` routes require the `Idempotency-Key` header (up to 255 characters, unique per user and operation). Resending the same key with the same route and body returns the stored response; reusing the key with a different route or body returns `409`. The `add_item` body is `{"product_id": 1, "quantity": 2}`; name and price come from the registered product.

### Products (`/products`) — token required

| Method | Route | Description |
| --- | --- | --- |
| POST | `/products/` | Create a product (admin only) |
| GET | `/products/` | List products |
| GET | `/products/{product_id}` | Product details |
| PATCH | `/products/{product_id}/stock` | Set stock (admin only) |

### Health

| Method | Route | Description |
| --- | --- | --- |
| GET | `/` | Simple API status |
| GET | `/health` | Health check |

## Technical decisions

- **Stock concurrency:** `add_item` locks the order with `UPDATE ... WHERE status = 'pending'` and reserves stock with `UPDATE products SET stock = stock - :qtd WHERE id = :id AND stock >= :qtd`. Because the check and decrement happen in the same atomic database statement, there is no race condition window; if stock is insufficient, the whole transaction rolls back and the API returns `409`. `remove_item` and `cancel` return the reserved stock, and `finish` only confirms the status (also with a conditional `UPDATE`), without decrementing again. The table also has `CHECK (stock >= 0)`. See tests in [tests/test_estoque_concorrencia.py](tests/test_estoque_concorrencia.py) and [tests/test_reserva_estoque.py](tests/test_reserva_estoque.py).
- **Write idempotency:** routes that create/modify/cancel/finish orders require `Idempotency-Key`. A unique constraint on `(user_id, key)` is inserted at the start of the same transaction as the operation: concurrent requests with the same key block until the first one commits, and the losing request rolls back and returns the stored response (`status_code` + JSON). The route + body hash (`scope`) prevents reusing the same key for a different operation (`409`), and any operation failure rolls back the key, allowing retries. The migration is in [alembic/versions/9f3a1c7d2e40_add_idempotency_records.py](alembic/versions/9f3a1c7d2e40_add_idempotency_records.py).
- **Portable database with a real pool:** SQLite (`dev`) uses `connect_args` with `timeout` and `check_same_thread=False`; PostgreSQL uses `QueuePool` (`pool_size=5`, `max_overflow=10`, `pool_timeout=30`, `pool_pre_ping=True`), so concurrent requests share connections with a queue and timeout instead of opening one connection per request. Migration [c3d4e5f6a7b8_add_query_indexes.py](alembic/versions/c3d4e5f6a7b8_add_query_indexes.py) creates composite indexes for `(user_id, status)` on orders and `product_id` on items, on top of the `UNIQUE (user_id, key)` already used by idempotency. Migrations and concurrency suites are validated against PostgreSQL 16 in CI.
- **Two-token auth:** short-lived access token and 7-day refresh token, both JWTs signed with the same secret but carrying a `type` claim (`access`/`refresh`). The authentication middleware rejects refresh tokens on protected routes, preventing misuse.
- **Server-side order recalculation:** item quantities and totals are recalculated from the items stored in the database, never trusting client-supplied values.
- **Startup configuration validation:** required variables (`SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`) are validated when the application starts, avoiding confusing failures at runtime.

## Tests

```bash
pip install -r requirements-dev.txt

# main suite (SQLite, fast)
pytest -q -m "not postgres"

# integration suite against real PostgreSQL (schema created by migrations)
docker compose up -d db
$env:POSTGRES_TEST_URL="postgresql+psycopg://orders:orders@127.0.0.1:5432/orders"   # Windows PowerShell
# export POSTGRES_TEST_URL=postgresql+psycopg://orders:orders@127.0.0.1:5432/orders # Linux/macOS
pytest -q -m postgres
```

The tests cover:
- stock concurrency (20 simultaneous reservations of the last item, partial stock, repeated finishing of the same order, item changes during finishing, cancellation vs. finishing);
- idempotency (required key, retry and 20 simultaneous requests with the same key, payload/route conflict, isolation between users, failure does not consume the key, retry on every order route);
- PostgreSQL (`QueuePool` pool, indexes created by migrations, full order flow, 20 simultaneous reservations of the last item and 20 retries with the same `Idempotency-Key` against the real database);
- authentication (sign-up, login, refresh, rejection of refresh token as access token);
- authorization (accessing another user's order, admin routes);
- order happy path (create product → order → item with stock reservation → finish → stock already reserved).

## Load testing (k6)

The script [k6/add_item.js](k6/add_item.js) measures the most critical write route (`POST /orders/order/add_item/{order_id}`) with [k6](https://k6.io/):

- `setup()` ensures an admin user, creates a product with a large stock and registers a load-test user;
- each VU (virtual user) creates its own order and, on every iteration, adds 1 unit with a unique `Idempotency-Key`;
- thresholds: `add_item_success > 99%` and `add_item_duration` with `p(95) < 750 ms`.

With k6 installed ([installation](https://k6.io/docs/get-started/installation/)) and the API running locally (`uvicorn main:app --reload`):

```bash
k6 run k6/add_item.js
```

Or through Docker Compose (the API must be running with PostgreSQL):

```bash
docker compose up --build -d
docker compose --profile loadtest run --rm k6
```

`ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env` must match the ones used by the API (the script uses that admin to create the product). Optional parameters via `-e` (`k6 run -e VUS=5 -e HOLD=10s k6/add_item.js`) or environment variables:

| Variable | Default | Description |
| --- | --- | --- |
| `BASE_URL` | `http://127.0.0.1:8000` | API URL |
| `VUS` | `10` | simultaneous virtual users |
| `RAMP_UP` | `5s` | gradual ramp-up of load |
| `HOLD` | `30s` | time holding peak load |
| `SLEEP` | `0` | pause between iterations, in seconds |
| `STOCK` | `1000000` | stock of the product created during setup |

## CI

The workflow in [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on pushes and pull requests to `main` and `develop` (and can be triggered manually), with two jobs:

- **test**: `postgres:16-alpine` service and execution of:

```bash
ruff check .
pytest -q -m "not postgres"
pytest -q -m postgres
```

- **load**: `postgres:16-alpine` service, starts the API connected to it, applies migrations and runs a k6 load smoke test (`VUS=5`, `HOLD=5s`) against `add_item`, validating latency and success thresholds. Until a dedicated cloud staging environment is configured, this job is the staging gate for `develop`.

## Workflow and contributing

This repository follows a lightweight Gitflow-style workflow: `main` holds production-ready releases, `develop` is the integration branch and staging candidate, and every change goes through a short-lived branch and a pull request into `develop`. Releases merge `develop` into `main` and are tagged `vX.Y.Z`. The backlog lives in GitHub Issues (with labels and milestones) and the Projects board. All issues, pull requests, branches, commits, and documentation are in English. See [CONTRIBUTING.md](CONTRIBUTING.md) for the full process.

## Project structure

```text
.
├── main.py                  # FastAPI app and route registration
├── config.py                # configuration (env), JWT and password hashing
├── auth_routes.py           # sign-up, login, refresh and profile (/me)
├── order_routes.py          # order routes
├── product_routes.py        # product and stock routes
├── dependencies.py          # database session, token validation and current user
├── idempotency.py           # Idempotency-Key validation and retry handling
├── models.py                # SQLAlchemy models
├── schemas.py               # Pydantic schemas
├── alembic/                 # migrations
├── tests/                   # tests (concurrency, auth, authorization, flow, Postgres)
├── k6/add_item.js           # k6 load test for the add_item route
├── Dockerfile               # API image
├── docker-compose.yml       # API + PostgreSQL 16 with healthcheck and volume
├── .github/
│   ├── workflows/ci.yml     # lint, tests and k6 smoke pipeline
│   ├── ISSUE_TEMPLATE/      # bug report, feature request and test task templates
│   └── pull_request_template.md
├── CONTRIBUTING.md          # branch model, commits, PR, release and staging workflow
├── ruff.toml                # linter configuration
├── requirements.txt
└── requirements-dev.txt
```
