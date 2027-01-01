# FastAPI Orders API

![CI](https://github.com/HutzzOne/fastapi-orders-api/actions/workflows/ci.yml/badge.svg)

API REST de pedidos construída com **FastAPI**, **SQLAlchemy** e **Alembic**. Usuários se cadastram, autenticam com JWT e gerenciam os próprios pedidos (criar, adicionar/remover itens, finalizar/cancelar). Administradores podem cadastrar produtos e consultar todos os pedidos.

> **Destaque técnico:** o controle de estoque é feito de forma segura contra concorrência. Ao adicionar itens, a API reserva o estoque com `UPDATE ... WHERE stock >= quantidade` (decremento atômico no banco), devolve ao remover itens ou cancelar o pedido, e usa `UPDATE` condicional no status (`WHERE status = 'pending'`) para garantir que o pedido só mude de estado uma vez — tudo na mesma transação, com `CHECK (stock >= 0)` na tabela. O comportamento é coberto por testes que disparam requisições simultâneas: [tests/test_estoque_concorrencia.py](tests/test_estoque_concorrencia.py) e [tests/test_reserva_estoque.py](tests/test_reserva_estoque.py).
>
> **Idempotência:** toda escrita de pedido exige o cabeçalho `Idempotency-Key`. A chave é registrada na mesma transação da operação (constraint única por usuário + chave), então retries após timeout ou requisições simultâneas com a mesma chave devolvem a resposta original sem reservar estoque duas vezes. Se a chave for reutilizada com payload/rota diferente, a API retorna `409`; se a operação falhar, a transação faz rollback e a chave continua disponível. Ver [tests/test_idempotency.py](tests/test_idempotency.py).
>
> **PostgreSQL de verdade:** a API roda em SQLite no desenvolvimento e em **PostgreSQL 16** com Docker Compose, com pool de conexões dimensionado (`pool_size=5`, `max_overflow=10`, `pool_timeout=30`, `pool_pre_ping=True`) e índices para as consultas de pedido/item (`ix_orders_user_status`, `ix_order_items_product_id`). As mesmas suítes de concorrência e idempotência rodam contra o Postgres no CI: [tests/test_postgres.py](tests/test_postgres.py).

## Stack

- Python 3.12+ (compatível com 3.10+)
- FastAPI + Uvicorn
- SQLAlchemy 2 (ORM) + SQLite (dev) / PostgreSQL 16 (Docker e produção) com `psycopg` 3
- Alembic (migrations)
- JWT (access + refresh token) com PyJWT
- bcrypt para hash de senha
- pytest + httpx (testes, incluindo concorrência)
- k6 (teste de carga)
- Ruff (lint)
- Docker / Docker Compose
- GitHub Actions (CI)

## Funcionalidades

- Cadastro e login (JSON e formulário OAuth2 para o botão **Authorize** do Swagger)
- Validação de entrada no cadastro e login: e-mail válido, nome obrigatório (até 100 caracteres após remover espaços) e senha de 8 a 72 bytes (limite do bcrypt)
- Access token de curta duração e refresh token de 7 dias, com `type` distinto (refresh não é aceito como access)
- Endpoint de perfil do usuário autenticado (`GET /auth/me`)
- Usuário admin definido por variáveis de ambiente no cadastro
- Cada usuário acessa apenas os próprios pedidos (admin acessa todos)
- CRUD de produtos com controle de estoque (criação/ajuste restritos a admin)
- Total e quantidade do pedido sempre recalculados a partir dos itens
- Pedidos finalizados ou cancelados não podem ser alterados
- Reserva atômica de estoque ao adicionar itens, com devolução na remoção/cancelamento (sem estoque negativo mesmo com requisições simultâneas)
- Idempotência nas rotas de escrita de pedido via `Idempotency-Key` (retries e duplicatas concorrentes não alteram estoque duas vezes)
- Suporte a PostgreSQL com pool de conexões e índices de consulta via migrations
- Validação de configuração no startup (falha cedo se variáveis obrigatórias estiverem ausentes/inválidas)
- Endpoint de health check (`GET /health`)
- Testes automatizados (auth, autorização, fluxo de pedido e concorrência de estoque)
- Teste de carga com k6 na rota `add_item`, com thresholds de sucesso e latência
- Lint com Ruff e pipeline de CI no GitHub Actions (testes + smoke test de carga)
- Execução local com Docker Compose

## Como rodar (local)

```bash
git clone <url-do-repositorio>
cd FastApiProject

python -m venv venv
# Windows: venv\Scripts\activate
# Linux/macOS: source venv/bin/activate

pip install -r requirements.txt

cp .env.example .env      # Windows: copy .env.example .env
# edite o .env e defina SECRET_KEY (chave longa/aleatória)

alembic upgrade head
uvicorn main:app --reload
```

A API sobe em `http://127.0.0.1:8000` e a documentação interativa fica em `http://127.0.0.1:8000/docs`. Por padrão usa `sqlite:///./banco.db`; para usar PostgreSQL localmente, defina `DATABASE_URL=postgresql+psycopg://orders:orders@127.0.0.1:5432/orders` no `.env` (ou suba o banco com `docker compose up db`).

## Como rodar com Docker (API + PostgreSQL)

Pré-requisito: Docker Desktop em execução.

```bash
cp .env.example .env      # configure SECRET_KEY
docker compose up --build
```

O Compose sobe o **PostgreSQL 16** com `healthcheck` (`pg_isready`) e volume `pgdata`, e só inicia a API depois que o banco aceita conexões. A API aplica as migrations (`alembic upgrade head`) no boot e fica disponível em `http://127.0.0.1:8000/docs`, conectada em `postgresql+psycopg://orders:orders@db:5432/orders`.

Para subir só o banco (e rodar a API local com `DATABASE_URL` apontando para `127.0.0.1:5432`):

```bash
docker compose up db
```

Para parar (sem apagar os dados):

```bash
docker compose down
```

## Variáveis de ambiente

| Variável | Obrigatória | Descrição |
| --- | --- | --- |
| `SECRET_KEY` | sim | Chave usada para assinar os tokens JWT (use um valor longo e aleatório) |
| `ALGORITHM` | não | Algoritmo do JWT (padrão: `HS256`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | sim | Validade do access token, em minutos |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | não | Credenciais que tornam o usuário admin no cadastro |
| `DATABASE_URL` | não | URL do banco (padrão: `sqlite:///./banco.db`; no Compose: `postgresql+psycopg://orders:orders@db:5432/orders`) |
| `POSTGRES_TEST_URL` | não | URL de um PostgreSQL real para a suíte `pytest -m postgres` (ex.: `postgresql+psycopg://orders:orders@127.0.0.1:5432/orders`) |

## Fluxo rápido (exemplo)

1. **Cadastrar usuário** — `POST /auth/register`
2. **Login** — `POST /auth/login` (retorna `token` e `refresh_token`)
3. **Consultar perfil** — `GET /auth/me` (com Bearer token)
4. **Autorizar no Swagger** com o `token` (Bearer)
5. **Criar produto** (admin) — `POST /products/` com `{"name": "Camiseta", "price": 59.9, "stock": 10}`
6. **Criar pedido** — `POST /orders/order` com o cabeçalho `Idempotency-Key: <uuid>`
7. **Adicionar item** — `POST /orders/order/add_item/{order_id}` com `{"product_id": 1, "quantity": 2}` e um novo `Idempotency-Key` (reserva o estoque)
8. **Finalizar pedido** — `POST /orders/order/finish/{order_id}` com um novo `Idempotency-Key` (confirma o pedido sem baixar o estoque novamente)

Use um valor único (por exemplo, um UUID) por operação. Em caso de timeout, reenvie a mesma requisição com a mesma chave para receber a resposta original sem duplicar o efeito.

Para criar o admin, cadastre-se em `/auth/register` usando o `ADMIN_EMAIL` e o `ADMIN_PASSWORD` definidos no `.env`.

## Endpoints

### Auth (`/auth`)

| Método | Rota | Descrição |
| --- | --- | --- |
| POST | `/auth/register` | Cadastra um usuário |
| POST | `/auth/login` | Login via JSON; retorna access e refresh token |
| POST | `/auth/login-form` | Login via formulário OAuth2 (usado pelo Swagger) |
| POST | `/auth/refresh` | Gera um novo access token a partir do refresh token |
| GET | `/auth/me` | Retorna os dados do usuário autenticado |

### Pedidos (`/orders`) — exigem token

| Método | Rota | Descrição |
| --- | --- | --- |
| POST | `/orders/order` | Cria um pedido vazio para o usuário logado |
| POST | `/orders/order/add_item/{order_id}` | Adiciona um item ao pedido |
| POST | `/orders/order/remove_item/{order_id}/{item_id}` | Remove um item do pedido |
| POST | `/orders/order/finish/{order_id}` | Finaliza o pedido |
| POST | `/orders/order/cancel/{order_id}` | Cancela o pedido |
| GET | `/orders/order/{order_id}` | Detalhes de um pedido |
| GET | `/orders/order_user/{user_id}` | Pedidos de um usuário |
| GET | `/orders/all` | Todos os pedidos (somente admin) |

Todas as rotas `POST` de pedido exigem o cabeçalho `Idempotency-Key` (até 255 caracteres, único por usuário e operação). Reenviar a mesma chave com a mesma rota e o mesmo corpo devolve a resposta gravada; reutilizar a chave com outra rota ou outro corpo retorna `409`. O corpo de `add_item` é `{"product_id": 1, "quantity": 2}`; nome e preço vêm do produto cadastrado.

### Produtos (`/products`) — exigem token

| Método | Rota | Descrição |
| --- | --- | --- |
| POST | `/products/` | Cadastra um produto (somente admin) |
| GET | `/products/` | Lista os produtos |
| GET | `/products/{product_id}` | Detalhes de um produto |
| PATCH | `/products/{product_id}/stock` | Define o estoque (somente admin) |

### Saúde

| Método | Rota | Descrição |
| --- | --- | --- |
| GET | `/` | Status simples da API |
| GET | `/health` | Health check |

## Decisões técnicas

- **Concorrência de estoque:** `add_item` trava o pedido com `UPDATE ... WHERE status = 'pending'` e reserva o estoque com `UPDATE products SET stock = stock - :qtd WHERE id = :id AND stock >= :qtd`. Como a checagem e o decremento acontecem na mesma instrução atômica do banco, não há janela de race condition; se o estoque for insuficiente a transação inteira faz rollback e a API retorna `409`. `remove_item` e `cancel` devolvem o estoque reservado, e `finish` apenas confirma o status (também com `UPDATE` condicional), sem decrementar novamente. A tabela também tem `CHECK (stock >= 0)`. Ver testes em [tests/test_estoque_concorrencia.py](tests/test_estoque_concorrencia.py) e [tests/test_reserva_estoque.py](tests/test_reserva_estoque.py).
- **Idempotência de escrita:** as rotas que criam/alteram/cancelam/finalizam pedido exigem `Idempotency-Key`. Uma constraint única em `(user_id, key)` é inserida no início da mesma transação da operação: requisições concorrentes com a mesma chave ficam bloqueadas até a primeira gravar, e a perdedora faz rollback e devolve a resposta salva (`status_code` + JSON). O hash da rota + corpo (`scope`) impede reutilizar a mesma chave para uma operação diferente (`409`), e qualquer falha da operação faz rollback da chave, permitindo retry. A migration correspondente está em [alembic/versions/9f3a1c7d2e40_add_idempotency_records.py](alembic/versions/9f3a1c7d2e40_add_idempotency_records.py).
- **Banco portável com pool real:** em SQLite (`dev`) usa `connect_args` com `timeout` e `check_same_thread=False`; em PostgreSQL usa `QueuePool` (`pool_size=5`, `max_overflow=10`, `pool_timeout=30`, `pool_pre_ping=True`), então requisições concorrentes compartilham conexões com fila e timeout definidos em vez de abrir uma conexão por requisição. A migration [c3d4e5f6a7b8_add_query_indexes.py](alembic/versions/c3d4e5f6a7b8_add_query_indexes.py) cria índices compostos para `(user_id, status)` em pedidos e `product_id` em itens, além do `UNIQUE (user_id, key)` já usado pela idempotência. As migrations e as suítes de concorrência são validadas contra PostgreSQL 16 no CI.
- **Auth com dois tokens:** access token curto e refresh token de 7 dias, ambos JWT assinados com o mesmo segredo mas com claim `type` (`access`/`refresh`). O middleware de autenticação rejeita refresh token em rotas protegidas, evitando uso indevido.
- **Recalculo do pedido no servidor:** quantidade e total são recalculados a partir dos itens no banco, não confiando em valores enviados pelo cliente.
- **Configuração validada no startup:** variáveis obrigatórias (`SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`) são validadas ao iniciar a aplicação, evitando falhas confusas em tempo de execução.

## Testes

```bash
pip install -r requirements-dev.txt

# suíte principal (SQLite, rápida)
pytest -q -m "not postgres"

# suíte de integração no PostgreSQL real (schema criado pelas migrations)
docker compose up -d db
set POSTGRES_TEST_URL=postgresql+psycopg://orders:orders@127.0.0.1:5432/orders   # Windows PowerShell
# export POSTGRES_TEST_URL=...                                                  # Linux/macOS
pytest -q -m postgres
```

Os testes cobrem:
- concorrência de estoque (20 reservas simultâneas do último item, estoque parcial, finalização repetida do mesmo pedido, alteração de itens durante finalização, cancelamento vs. finalização);
- idempotência (chave obrigatória, retry e 20 requisições simultâneas com a mesma chave, conflito de payload/rota, isolamento entre usuários, falha não consome a chave, retry de todas as rotas de pedido);
- PostgreSQL (pool `QueuePool`, índices criados pelas migrations, fluxo completo de pedido, 20 reservas simultâneas do último item e 20 retries com a mesma `Idempotency-Key` contra o banco real);
- autenticação (cadastro, login, refresh, rejeição de refresh como access);
- autorização (acesso a pedido de outro usuário, rotas admin);
- fluxo feliz de pedido (criar produto → pedido → item com reserva → finalizar → estoque já reservado).

## Teste de carga (k6)

O script [k6/add_item.js](k6/add_item.js) mede a rota de escrita mais crítica (`POST /orders/order/add_item/{order_id}`) com o [k6](https://k6.io/):

- o `setup()` garante um usuário admin, cria um produto com estoque grande e registra um usuário de carga;
- cada VU (usuário virtual) cria um pedido próprio e, a cada iteração, adiciona 1 unidade com um `Idempotency-Key` único;
- thresholds: `add_item_success > 99%` e `add_item_duration` com `p(95) < 750 ms`.

Com o k6 instalado ([instalação](https://k6.io/docs/get-started/installation/)) e a API rodando localmente (`uvicorn main:app --reload`):

```bash
k6 run k6/add_item.js
```

Ou via Docker Compose (a API precisa estar de pé com PostgreSQL):

```bash
docker compose up --build -d
docker compose --profile loadtest run --rm k6
```

O `ADMIN_EMAIL` e o `ADMIN_PASSWORD` do `.env` precisam ser os mesmos usados pela API (o script usa esse admin para cadastrar o produto). Parâmetros opcionais, via `-e` (`k6 run -e VUS=5 -e HOLD=10s k6/add_item.js`) ou variáveis de ambiente:

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `BASE_URL` | `http://127.0.0.1:8000` | URL da API |
| `VUS` | `10` | usuários virtuais simultâneos |
| `RAMP_UP` | `5s` | subida gradual da carga |
| `HOLD` | `30s` | tempo mantendo a carga máxima |
| `SLEEP` | `0` | pausa entre iterações, em segundos |
| `STOCK` | `1000000` | estoque do produto criado no setup |

## CI

O workflow em [`.github/workflows/ci.yml`](.github/workflows/ci.yml) roda em push/PR na `main` com dois jobs:

- **test**: serviço `postgres:16-alpine` e execução de:

```bash
ruff check .
pytest -q -m "not postgres"
pytest -q -m postgres
```

- **load**: serviço `postgres:16-alpine`, sobe a API conectada a ele, aplica as migrations e roda um smoke test de carga com k6 (`VUS=5`, `HOLD=5s`) contra `add_item`, validando os thresholds de latência e sucesso.

## Estrutura

```text
.
├── main.py                  # app FastAPI e registro das rotas
├── config.py                # configuração (env), JWT e hash de senha
├── auth_routes.py           # cadastro, login, refresh e perfil (/me)
├── order_routes.py          # rotas de pedidos
├── product_routes.py        # rotas de produtos e estoque
├── dependencies.py          # sessão do banco, validação do token e usuário atual
├── idempotency.py           # validação da Idempotency-Key e controle de retries
├── models.py                # modelos SQLAlchemy
├── schemas.py               # schemas Pydantic
├── alembic/                 # migrations
├── tests/                   # testes (concorrência, auth, autorização, fluxo, Postgres)
├── k6/add_item.js           # teste de carga (k6) da rota add_item
├── Dockerfile               # imagem da API
├── docker-compose.yml       # sobe API + PostgreSQL 16 com healthcheck e volume
├── .github/workflows/ci.yml # pipeline de lint + testes
├── ruff.toml                # configuração do linter
├── requirements.txt
└── requirements-dev.txt
```
