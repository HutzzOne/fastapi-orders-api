import asyncio

import httpx

from main import app
from auth_routes import generate_token
from models import Order, OrderItem, Product, User

N_REQUISICOES = 20


def criar_usuarios(session, n):
    usuarios = [User(name=f"user{i}", email=f"user{i}@example.com", password="x") for i in range(n)]
    session.add_all(usuarios)
    session.commit()
    return [{"Authorization": f"Bearer {generate_token(u.id)}"} for u in usuarios]


def criar_produto(session, stock):
    produto = Product(name="Último item", price=10.0, stock=stock)
    session.add(produto)
    session.commit()
    return produto.id


async def criar_pedido_com_item(client, headers, product_id, quantity=1):
    order = (await client.post("/orders/order", headers=headers)).json()["order"]
    r = await client.post(
        f"/orders/order/add_item/{order['id']}",
        json={"product_id": product_id, "quantity": quantity},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return order["id"]


async def reservar_e_finalizar_simultaneamente(chamadas):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        pedidos = [
            (await client.post("/orders/order", headers=h)).json()["order"]["id"]
            for h, _ in chamadas["pedidos"]
        ]
        adicoes = await asyncio.gather(*[
            client.post(
                f"/orders/order/add_item/{order_id}",
                json={"product_id": pid, "quantity": 1},
                headers=h,
            )
            for (h, pid), order_id in zip(chamadas["pedidos"], pedidos)
        ])
        vencedores = [
            (order_id, h)
            for (h, _), order_id, r in zip(chamadas["pedidos"], pedidos, adicoes)
            if r.status_code == 200
        ]
        finalizacoes = await asyncio.gather(*[
            client.post(f"/orders/order/finish/{order_id}", headers=h)
            for order_id, h in vencedores
        ])
    return [r.status_code for r in adicoes], [r.status_code for r in finalizacoes]


def test_20_pedidos_disputando_o_ultimo_item(session):
    headers = criar_usuarios(session, N_REQUISICOES)
    product_id = criar_produto(session, stock=1)

    add_status, finish_status = asyncio.run(reservar_e_finalizar_simultaneamente(
        {"pedidos": [(h, product_id) for h in headers]}
    ))

    assert add_status.count(200) == 1
    assert add_status.count(409) == N_REQUISICOES - 1
    assert finish_status == [200]
    session.expire_all()
    assert session.get(Product, product_id).stock == 0
    assert session.query(Order).filter(Order.status == "completed").count() == 1
    assert session.query(Order).filter(Order.status == "pending").count() == N_REQUISICOES - 1


def test_estoque_parcial_nunca_fica_negativo(session):
    headers = criar_usuarios(session, N_REQUISICOES)
    product_id = criar_produto(session, stock=5)

    add_status, finish_status = asyncio.run(reservar_e_finalizar_simultaneamente(
        {"pedidos": [(h, product_id) for h in headers]}
    ))

    assert add_status.count(200) == 5
    assert add_status.count(409) == N_REQUISICOES - 5
    assert finish_status.count(200) == 5
    session.expire_all()
    assert session.get(Product, product_id).stock == 0


def test_mesmo_pedido_finalizado_varias_vezes_baixa_estoque_uma_vez(session):
    headers = criar_usuarios(session, 1)[0]
    product_id = criar_produto(session, stock=10)

    async def cenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            order_id = await criar_pedido_com_item(client, headers, product_id, quantity=3)
            respostas = await asyncio.gather(*[
                client.post(f"/orders/order/finish/{order_id}", headers=headers)
                for _ in range(N_REQUISICOES)
            ])
        return [r.status_code for r in respostas]

    status = asyncio.run(cenario())

    assert status.count(200) == 1
    session.expire_all()
    assert session.get(Product, product_id).stock == 7


def test_adicionar_itens_durante_finalizacao_mantem_estoque_consistente(session):
    headers = criar_usuarios(session, 1)[0]
    product_id = criar_produto(session, stock=100)

    async def cenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            order_id = await criar_pedido_com_item(client, headers, product_id)
            add = [
                client.post(
                    f"/orders/order/add_item/{order_id}",
                    json={"product_id": product_id, "quantity": 1},
                    headers=headers,
                )
                for _ in range(N_REQUISICOES)
            ]
            finish = client.post(f"/orders/order/finish/{order_id}", headers=headers)
            respostas = await asyncio.gather(*add[:10], finish, *add[10:])
            return order_id, respostas[10].status_code

    order_id, status_finish = asyncio.run(cenario())

    assert status_finish == 200
    session.expire_all()
    itens = session.query(OrderItem).filter(OrderItem.order_id == order_id).all()
    assert session.get(Product, product_id).stock == 100 - sum(i.quantity for i in itens)
    assert session.get(Order, order_id).quantity == sum(i.quantity for i in itens)


def test_adicionar_e_remover_itens_simultaneamente_mantem_totais(session):
    headers = criar_usuarios(session, 1)[0]
    product_id = criar_produto(session, stock=100)

    async def cenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            order_id = await criar_pedido_com_item(client, headers, product_id)
            for _ in range(N_REQUISICOES - 1):
                await client.post(
                    f"/orders/order/add_item/{order_id}",
                    json={"product_id": product_id, "quantity": 1},
                    headers=headers,
                )
            item_ids = [i.id for i in session.query(OrderItem).filter(OrderItem.order_id == order_id)]
            await asyncio.gather(*[
                chamada
                for item_id in item_ids
                for chamada in (
                    client.post(f"/orders/order/remove_item/{order_id}/{item_id}", headers=headers),
                    client.post(
                        f"/orders/order/add_item/{order_id}",
                        json={"product_id": product_id, "quantity": 1},
                        headers=headers,
                    ),
                )
            ])
            return order_id

    order_id = asyncio.run(cenario())

    session.expire_all()
    itens = session.query(OrderItem).filter(OrderItem.order_id == order_id).all()
    order = session.get(Order, order_id)
    assert order.quantity == sum(i.quantity for i in itens)
    assert order.price == round(sum(i.price * i.quantity for i in itens), 2)
