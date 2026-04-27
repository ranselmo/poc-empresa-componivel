import os, json, asyncio, logging
from uuid import UUID
import aio_pika
from aio_pika import ExchangeType, DeliveryMode, Message

from app.domain.events import (
    PedidoCriado, PedidoConfirmado, PedidoCancelado,
    EstoqueReservado, EstoqueInsuficiente,
)

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://poc:poc123@localhost:5672/")
logger = logging.getLogger("cell-pedidos.messaging")


# ── Producer ───────────────────────────────────────────────────────

async def _get_channel() -> aio_pika.Channel:
    conn = await aio_pika.connect_robust(RABBITMQ_URL)
    return await conn.channel()


async def publicar_evento(evento) -> None:
    conn = await aio_pika.connect_robust(RABBITMQ_URL)
    async with conn:
        channel = await conn.channel()
        exchange = await channel.declare_exchange(
            "dominio.pedidos", ExchangeType.TOPIC, durable=True
        )
        body = evento.model_dump_json().encode()
        routing_key = f"pedido.{evento.event_type.lower()}"
        await exchange.publish(
            Message(body=body, content_type="application/json",
                    delivery_mode=DeliveryMode.PERSISTENT),
            routing_key=routing_key,
        )
        logger.info(f"Publicado: {evento.event_type} routing_key={routing_key}")


# ── Consumer ───────────────────────────────────────────────────────

async def iniciar_consumidor():
    """Ouve eventos do domínio Estoque e atualiza pedidos."""
    from app.infra.db import get_session, buscar_pedido, salvar_pedido

    conn = await aio_pika.connect_robust(RABBITMQ_URL)
    channel = await conn.channel()
    await channel.set_qos(prefetch_count=10)

    exchange_estoque = await channel.declare_exchange(
        "dominio.estoque", ExchangeType.TOPIC, durable=True
    )
    queue = await channel.declare_queue("pedidos.from-estoque", durable=True)
    await queue.bind(exchange_estoque, routing_key="estoque.*")

    logger.info("Consumer Pedidos aguardando eventos de Estoque...")

    async with queue.iterator() as msgs:
        async for msg in msgs:
            async with msg.process():
                try:
                    await _processar_mensagem(msg.body)
                except Exception as e:
                    logger.error(f"Erro ao processar mensagem: {e}", exc_info=True)


async def _processar_mensagem(body: bytes) -> None:
    from app.infra.db import get_session, buscar_pedido, salvar_pedido

    payload = json.loads(body)
    event_type = payload.get("event_type")

    async with get_session() as session:
        if event_type == "EstoqueReservado":
            ev = EstoqueReservado(**payload)
            pedido = await buscar_pedido(ev.pedido_id, session)
            if pedido:
                pedido.confirmar()
                await salvar_pedido(pedido, session)
                await publicar_evento(PedidoConfirmado(
                    pedido_id=pedido.id,
                    cliente_id=pedido.cliente_id,
                    valor_total=pedido.valor_total,
                ))
                logger.info(f"Pedido {pedido.id} CONFIRMADO")

        elif event_type == "EstoqueInsuficiente":
            ev = EstoqueInsuficiente(**payload)
            pedido = await buscar_pedido(ev.pedido_id, session)
            if pedido:
                pedido.cancelar()
                await salvar_pedido(pedido, session)
                await publicar_evento(PedidoCancelado(
                    pedido_id=pedido.id,
                    motivo=f"Estoque insuficiente para produto {ev.produto_id}",
                ))
                logger.info(f"Pedido {pedido.id} CANCELADO por estoque insuficiente")
        else:
            logger.warning(f"Evento desconhecido ignorado: {event_type}")
