import os, json, logging
from uuid import UUID
import aio_pika
from aio_pika import ExchangeType, DeliveryMode, Message

from app.domain.events import (
    PedidoCriado, EstoqueReservado, EstoqueInsuficiente, ItemEvento,
)

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://poc:poc123@localhost:5672/")
logger = logging.getLogger("cell-estoque.messaging")


async def publicar_evento(evento) -> None:
    conn = await aio_pika.connect_robust(RABBITMQ_URL)
    async with conn:
        channel = await conn.channel()
        exchange = await channel.declare_exchange(
            "dominio.estoque", ExchangeType.TOPIC, durable=True
        )
        body = evento.model_dump_json().encode()
        routing_key = f"estoque.{evento.event_type.lower()}"
        await exchange.publish(
            Message(body=body, content_type="application/json",
                    delivery_mode=DeliveryMode.PERSISTENT),
            routing_key=routing_key,
        )
        logger.info(f"Publicado: {evento.event_type}")


async def iniciar_consumidor():
    """Ouve PedidoCriado e tenta reservar estoque."""
    from app.infra.db import get_session, buscar_produto, salvar_produto

    conn = await aio_pika.connect_robust(RABBITMQ_URL)
    channel = await conn.channel()
    await channel.set_qos(prefetch_count=10)

    exchange_pedidos = await channel.declare_exchange(
        "dominio.pedidos", ExchangeType.TOPIC, durable=True
    )
    queue = await channel.declare_queue("estoque.from-pedidos", durable=True)
    await queue.bind(exchange_pedidos, routing_key="pedido.pedidocriado")

    logger.info("Consumer Estoque aguardando eventos de Pedidos...")

    async with queue.iterator() as msgs:
        async for msg in msgs:
            async with msg.process():
                try:
                    await _processar_pedido_criado(json.loads(msg.body))
                except Exception as e:
                    logger.error(f"Erro: {e}", exc_info=True)


async def _processar_pedido_criado(payload: dict) -> None:
    from app.infra.db import get_session, buscar_produto, salvar_produto

    ev = PedidoCriado(**payload)
    logger.info(f"Processando PedidoCriado {ev.pedido_id} com {len(ev.itens)} itens")

    async with get_session() as session:
        itens_reservados = []

        for item in ev.itens:
            produto_id = UUID(str(item.produto_id))
            produto = await buscar_produto(produto_id, session)

            if produto is None:
                logger.warning(f"Produto {produto_id} não encontrado")
                await publicar_evento(EstoqueInsuficiente(
                    pedido_id=ev.pedido_id,
                    produto_id=produto_id,
                    quantidade_solicitada=item.quantidade,
                    quantidade_disponivel=0,
                ))
                return

            if not produto.reservar(item.quantidade):
                logger.warning(f"Estoque insuficiente: produto={produto_id} disponivel={produto.quantidade_disponivel} solicitado={item.quantidade}")
                await publicar_evento(EstoqueInsuficiente(
                    pedido_id=ev.pedido_id,
                    produto_id=produto_id,
                    quantidade_solicitada=item.quantidade,
                    quantidade_disponivel=produto.quantidade_disponivel,
                ))
                return

            await salvar_produto(produto, session)
            itens_reservados.append(ItemEvento(
                produto_id=produto.id,
                quantidade=item.quantidade,
                preco_unitario=produto.preco,
            ))

    await publicar_evento(EstoqueReservado(
        pedido_id=ev.pedido_id,
        itens_reservados=itens_reservados,
    ))
    logger.info(f"EstoqueReservado publicado para pedido {ev.pedido_id}")
