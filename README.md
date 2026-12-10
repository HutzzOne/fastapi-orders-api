# FastAPI Orders API

![CI](https://github.com/HutzzOne/fastapi-orders-api/actions/workflows/ci.yml/badge.svg)

API REST de pedidos constru?da com **FastAPI**, **SQLAlchemy** e **Alembic**. Usu?rios se cadastram, autenticam com JWT e gerenciam os pr?prios pedidos (criar, adicionar/remover itens, finalizar/cancelar). Administradores podem cadastrar produtos e consultar todos os pedidos.

> **Destaque t?cnico:** o controle de estoque ? feito de forma segura contra concorr?ncia. Ao finalizar um pedido, a API usa UPDATE condicional para garantir que o pedido s? saia de pending uma vez e faz a baixa de estoque com UPDATE ... WHERE stock >= quantidade (decremento at?mico no banco) dentro de uma ?nica transa??o, com CHECK (stock >= 0) na tabela. O comportamento ? coberto por testes que disparam requisi??es simult?neas: [tests/test_estoque_concorrencia.py](tests/test_estoque_concorrencia.py).

## Stack

- Python 3.12+ (compat?vel com 3.10+)
- FastAPI + Uvicorn
- SQLAlchemy 2 (ORM) + SQLite
- Alembic (migrations)
- JWT (access + refresh token) com PyJWT
- bcrypt para hash de senha
- pytest + httpx (testes, incluindo concorr?ncia)
- Ruff (lint)
- Docker / Docker Compose
- GitHub Actions (CI)

## Funcionalidades

- Cadastro e login (JSON e formul?rio OAuth2 para o bot?o **Authorize** do Swagger)
- Access token de curta dura??o e refresh token de 7 dias, com 	ype distinto (refresh n?o ? aceito como access)
- Usu?rio admin definido por vari?veis de ambiente no cadastro
- Cada usu?rio acessa apenas os pr?prios pedidos (admin acessa todos)
- CRUD de produtos com controle de estoque (cria??o/ajuste restritos a admin)
- Total e quantidade do pedido sempre recalculados a partir dos itens
- Pedidos finalizados ou cancelados n?o podem ser alterados
- Baixa at?mica de estoque na finaliza??o (sem estoque negativo mesmo com requisi??es simult?neas)
- Valida??o de configura??o no startup (falha cedo se vari?veis obrigat?rias estiverem ausentes/inv?lidas)
- Endpoint de health check (GET /health)
- Testes automatizados (auth, autoriza??o, fluxo de pedido e concorr?ncia de estoque)
- Lint com Ruff e pipeline de CI no GitHub Actions
- Execu??o local com Docker Compose

## Como rodar (local)

`ash
git clone <url-do-repositorio>
cd FastApiProject

python -m venv venv
# Windows: venv\Scripts\activate
# Linux/macOS: source venv/bin/activate

pip install -r requirements.txt

cp .env.example .env      # Windows: copy .env.example .env
# edite o .env e defina SECRET_KEY (chave longa/aleat?ria)

alembic upgrade head
uvicorn main:app --reload
`

A API sobe em http://127.0.0.1:8000 e a documenta??o interativa fica em http://127.0.0.1:8000/docs.

## Como rodar com Docker

Pr?-requisito: Docker Desktop em execu??o.

`ash
cp .env.example .env      # configure SECRET_KEY
docker compose up --build
`

A API fica dispon?vel em http://127.0.0.1:8000/docs. O banco SQLite ? persistido no volume ./data.

Para parar:

`ash
docker compose down
`

## Vari?veis de ambiente

| Vari?vel | Obrigat?ria | Descri??o |
| --- | --- | --- |
| SECRET_KEY | sim | Chave usada para assinar os tokens JWT (use um valor longo e aleat?rio) |
| ALGORITHM | n?o | Algoritmo do JWT (padr?o: HS256) |
| ACCESS_TOKEN_EXPIRE_MINUTES | sim | Validade do access token, em minutos |
| ADMIN_EMAIL / ADMIN_PASSWORD | n?o | Credenciais que tornam o usu?rio admin no cadastro |
| DATABASE_URL | n?o | URL do banco (padr?o: sqlite:///./banco.db) |

## Fluxo r?pido (exemplo)

1. **Cadastrar usu?rio** ? POST /auth/register
2. **Login** ? POST /auth/login (retorna 	oken e 
efresh_token)
3. **Autorizar no Swagger** com o 	oken (Bearer)
4. **Criar produto** (admin) ? POST /products/ com {"name": "Camiseta", "price": 59.9, "stock": 10}
5. **Criar pedido** ? POST /orders/order
6. **Adicionar item** ? POST /orders/order/add_item/{order_id} com {"product_id": 1, "quantity": 2}
7. **Finalizar pedido** ? POST /orders/order/finish/{order_id} (baixa o estoque de forma at?mica)

Para criar o admin, cadastre-se em /auth/register usando o ADMIN_EMAIL e o ADMIN_PASSWORD definidos no .env.

## Endpoints

### Auth (/auth)

| M?todo | Rota | Descri??o |
| --- | --- | --- |
| POST | /auth/register | Cadastra um usu?rio |
| POST | /auth/login | Login via JSON; retorna access e refresh token |
| POST | /auth/login-form | Login via formul?rio OAuth2 (usado pelo Swagger) |
| POST | /auth/refresh | Gera um novo access token a partir do refresh token |
| GET | /auth/me | Retorna os dados do usu?rio autenticado |

### Pedidos (/orders) ? exigem token

| M?todo | Rota | Descri??o |
| --- | --- | --- |
| POST | /orders/order | Cria um pedido vazio para o usu?rio logado |
| POST | /orders/order/add_item/{order_id} | Adiciona um item ao pedido |
| POST | /orders/order/remove_item/{order_id}/{item_id} | Remove um item do pedido |
| POST | /orders/order/finish/{order_id} | Finaliza o pedido |
| POST | /orders/order/cancel/{order_id} | Cancela o pedido |
| GET | /orders/order/{order_id} | Detalhes de um pedido |
| GET | /orders/order_user/{user_id} | Pedidos de um usu?rio |
| GET | /orders/all | Todos os pedidos (somente admin) |

O corpo de dd_item ? {"product_id": 1, "quantity": 2}; nome e pre?o v?m do produto cadastrado.

### Produtos (/products) ? exigem token

| M?todo | Rota | Descri??o |
| --- | --- | --- |
| POST | /products/ | Cadastra um produto (somente admin) |
| GET | /products/ | Lista os produtos |
| GET | /products/{product_id} | Detalhes de um produto |
| PATCH | /products/{product_id}/stock | Define o estoque (somente admin) |

### Sa?de

| M?todo | Rota | Descri??o |
| --- | --- | --- |
| GET | / | Status simples da API |
| GET | /health | Health check |

## Decis?es t?cnicas

- **Concorr?ncia de estoque:** a finaliza??o marca o pedido como completed com UPDATE ... WHERE status = 'pending' (s? uma requisi??o vence). Em seguida, para cada produto, executa UPDATE products SET stock = stock - :qtd WHERE id = :id AND stock >= :qtd. Como a checagem e o decremento acontecem na mesma instru??o at?mica do banco, n?o h? janela de race condition; se o estoque for insuficiente a transa??o inteira faz rollback e a API retorna 409. A tabela tamb?m tem CHECK (stock >= 0). Ver testes em [tests/test_estoque_concorrencia.py](tests/test_estoque_concorrencia.py).
- **Auth com dois tokens:** access token curto e refresh token de 7 dias, ambos JWT assinados com o mesmo segredo mas com claim 	ype (ccess/
efresh). O middleware de autentica??o rejeita refresh token em rotas protegidas, evitando uso indevido.
- **Recalculo do pedido no servidor:** quantidade e total s?o recalculados a partir dos itens no banco, n?o confiando em valores enviados pelo cliente.
- **Configura??o validada no startup:** vari?veis obrigat?rias (SECRET_KEY, ACCESS_TOKEN_EXPIRE_MINUTES) s?o validadas ao iniciar a aplica??o, evitando falhas confusas em tempo de execu??o.

## Testes

`ash
pip install -r requirements-dev.txt
pytest -q
`

Os testes cobrem:
- concorr?ncia de estoque (20 finaliza??es simult?neas, finaliza??o repetida do mesmo pedido, altera??o de itens durante finaliza??o);
- autentica??o (cadastro, login, refresh, rejei??o de refresh como access);
- autoriza??o (acesso a pedido de outro usu?rio, rotas admin);
- fluxo feliz de pedido (criar produto ? pedido ? item ? finalizar ? estoque baixado).

## CI

O workflow em [.github/workflows/ci.yml](.github/workflows/ci.yml) roda em push/PR na main e executa:

`ash
ruff check .
pytest -q
`

## Estrutura

`
.
??? main.py                 # app FastAPI e registro das rotas
??? config.py               # configura??o (env), JWT e hash de senha
??? auth_routes.py          # cadastro, login e refresh
??? order_routes.py         # rotas de pedidos
??? product_routes.py       # rotas de produtos e estoque
??? dependencies.py         # sess?o do banco, valida??o do token e usu?rio atual
??? models.py               # modelos SQLAlchemy
??? schemas.py              # schemas Pydantic
??? alembic/                # migrations
??? tests/                  # testes (concorr?ncia, auth, autoriza??o, fluxo)
??? Dockerfile              # imagem da API
??? docker-compose.yml      # sobe a API com volume para o SQLite
??? .github/workflows/ci.yml# pipeline de lint + testes
??? ruff.toml               # configura??o do linter
??? requirements.txt
??? requirements-dev.txt
`
