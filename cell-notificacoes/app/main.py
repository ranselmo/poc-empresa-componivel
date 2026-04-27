import asyncio, logging, os, json
from contextlib import asynccontextmanager
from uuid import UUID, uuid4
from datetime import datetime, timezone
from fastapi import FastAPI, APIRouter
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import String, DateTime, select
from contextlib import asynccontextmanager as acm
import aio_pika
from aio_pika import ExchangeType, DeliveryMode, Message
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_fastapi_instrumentator import Instrumentator

from app.domain.events import PedidoConfirmado, PedidoCancelado, NotificacaoEnviada

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
logger = logging.getLogger("cell-notificacoes")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://notificacoes:notif123@localhost:5435/notificacoes")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://poc:poc123@localhost:5672/")

engine = create_async_engine(DATABASE_URL, echo=False, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class NotificacaoModel(Base):
    __tablename__ = "notificacoes"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    destinatario_id: Mapped[str] = mapped_column(String, nullable=False)
    tipo: Mapped[str] = mapped_column(String, nullable=False)
    canal: Mapped[str] = mapped_column(String, nullable=False)
    conteudo: Mapped[str] = mapped_column(String, nullable=False)
    enviado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@acm
async def get_session():
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def salvar_notificacao(notif: NotificacaoModel):
    async with get_session() as session:
        session.add(notif)


async def listar_notificacoes() -> list[dict]:
    async with get_session() as session:
        result = await session.execute(
            select(NotificacaoModel).order_by(NotificacaoModel.enviado_em.desc()).limit(50)
        )
        return [
            {"id": n.id, "destinatario_id": n.destinatario_id, "tipo": n.tipo,
             "canal": n.canal, "conteudo": n.conteudo, "enviado_em": n.enviado_em.isoformat()}
            for n in result.scalars().all()
        ]


async def publicar_evento(evento) -> None:
    conn = await aio_pika.connect_robust(RABBITMQ_URL)
    async with conn:
        channel = await conn.channel()
        exchange = await channel.declare_exchange("dominio.notificacoes", ExchangeType.TOPIC, durable=True)
        await exchange.publish(
            Message(body=evento.model_dump_json().encode(), content_type="application/json",
                    delivery_mode=DeliveryMode.PERSISTENT),
            routing_key=f"notificacao.{evento.event_type.lower()}",
        )


async def _enviar_notificacao(destinatario_id: UUID, tipo: str, conteudo: str) -> None:
    """Simula o envio (em produção: SMTP, Twilio, etc)."""
    logger.info(f"[NOTIFICACAO] tipo={tipo} destinatario={destinatario_id} | {conteudo}")
    notif = NotificacaoModel(
        id=str(uuid4()),
        destinatario_id=str(destinatario_id),
        tipo=tipo,
        canal="email",
        conteudo=conteudo,
        enviado_em=datetime.now(timezone.utc),
    )
    await salvar_notificacao(notif)
    await publicar_evento(NotificacaoEnviada(
        destinatario_id=destinatario_id,
        tipo=tipo,
        canal="email",
    ))


async def iniciar_consumidor():
    conn = await aio_pika.connect_robust(RABBITMQ_URL)
    channel = await conn.channel()
    await channel.set_qos(prefetch_count=10)

    exchange_pedidos = await channel.declare_exchange("dominio.pedidos", ExchangeType.TOPIC, durable=True)
    queue = await channel.declare_queue("notificacoes.from-pedidos", durable=True)
    await queue.bind(exchange_pedidos, routing_key="pedido.pedidoconfirmado")
    await queue.bind(exchange_pedidos, routing_key="pedido.pedidocancelado")

    logger.info("Consumer Notificações aguardando eventos de Pedidos...")

    async with queue.iterator() as msgs:
        async for msg in msgs:
            async with msg.process():
                try:
                    payload = json.loads(msg.body)
                    event_type = payload.get("event_type")
                    if event_type == "PedidoConfirmado":
                        ev = PedidoConfirmado(**payload)
                        await _enviar_notificacao(
                            ev.cliente_id,
                            "PEDIDO_CONFIRMADO",
                            f"Seu pedido {ev.pedido_id} foi confirmado! Total: R${ev.valor_total:.2f}",
                        )
                    elif event_type == "PedidoCancelado":
                        ev = PedidoCancelado(**payload)
                        await _enviar_notificacao(
                            ev.pedido_id,  # usa como destinatário para demo
                            "PEDIDO_CANCELADO",
                            f"Seu pedido {ev.pedido_id} foi cancelado. Motivo: {ev.motivo}",
                        )
                except Exception as e:
                    logger.error(f"Erro ao processar notificação: {e}", exc_info=True)


# ── FastAPI ─────────────────────────────────────────────────────────

router = APIRouter(prefix="/notificacoes", tags=["notificacoes"])


@router.get("/")
async def listar():
    return await listar_notificacoes()


@router.get("/health")
async def health():
    return {"status": "ok", "cell": "notificacoes"}


def setup_telemetry():
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://jaeger:4317")
    provider = TracerProvider()
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_telemetry()
    await init_db()
    logger.info("DB inicializado — célula Notificações pronta")
    task = asyncio.create_task(iniciar_consumidor())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="PBC — Notificações",
    version="1.0.0",
    description="Packaged Business Capability: envia notificações ao cliente.",
    lifespan=lifespan,
)

Instrumentator().instrument(app).expose(app, endpoint="/metrics")
FastAPIInstrumentor.instrument_app(app)
app.include_router(router)


@app.get("/health", tags=["infra"])
async def health_root():
    return {"status": "ok", "cell": "notificacoes", "version": "1.0.0"}
