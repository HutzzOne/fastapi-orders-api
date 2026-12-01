# FastAPI Orders API

API REST de pedidos com autenticação JWT, construída com **FastAPI**, **SQLAlchemy** e **Alembic**.

Usuários se cadastram, fazem login e gerenciam os próprios pedidos: criam, adicionam e removem itens, finalizam ou cancelam. Administradores podem ver todos os pedidos.

## Tecnologias

- Python 3.10+
- FastAPI e Uvicorn
- SQLAlchemy 2 (ORM) e SQLite
- Alembic (migrations)
- JWT (access e refresh token) e bcrypt para senhas

## Funcionalidades

- Cadastro e login (JSON e formulário OAuth2, que é o botão **Authorize** do Swagger)
- Access token de curta duração e refresh token de 7 dias, que não são aceitos no lugar um do outro
- Usuário admin definido por variáveis de ambiente
- Cada usuário só acessa os próprios pedidos (admin acessa todos)
- O total e a quantidade do pedido são sempre recalculados a partir dos itens
- Pedidos finalizados ou cancelados não podem mais ser alterados

## Como rodar

```bash
git clone <url-do-repositorio>
cd FastApiProject

python -m venv venv
# Windows: venv\Scripts\activate
# Linux/macOS: source venv/bin/activate

pip install -r requirements.txt

cp .env.example .env      # Windows: copy .env.example .env
# edite o .env e defina SECRET_KEY, ADMIN_EMAIL e ADMIN_PASSWORD

alembic upgrade head
uvicorn main:app --reload
```

A documentação interativa fica em http://127.0.0.1:8000/docs.

Para criar o admin, cadastre-se em `/auth/register` com o `ADMIN_EMAIL` e o `ADMIN_PASSWORD` definidos no `.env`.

## Variáveis de ambiente

| Variável | Descrição |
| --- | --- |
| `SECRET_KEY` | Chave usada para assinar os tokens JWT |
| `ALGORITHM` | Algoritmo do JWT (ex.: `HS256`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Validade do access token, em minutos |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | Credenciais que tornam o usuário admin no cadastro |

## Endpoints

### Auth (`/auth`)

| Método | Rota | Descrição |
| --- | --- | --- |
| POST | `/auth/register` | Cadastra um usuário |
| POST | `/auth/login` | Login via JSON; retorna access e refresh token |
| POST | `/auth/login-form` | Login via formulário OAuth2 (usado pelo Swagger) |
| POST | `/auth/refresh` | Gera um novo access token a partir do refresh token |

### Pedidos (`/orders`), que exigem token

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

## Estrutura

```
main.py           # app FastAPI, configuração e hash de senha
auth_routes.py    # cadastro, login e refresh
order_routes.py   # rotas de pedidos
dependencies.py   # sessão do banco, validação do token e usuário atual
models.py         # modelos SQLAlchemy
schemas.py        # schemas Pydantic
alembic/          # migrations
```
