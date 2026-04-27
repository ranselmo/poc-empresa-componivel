import asyncio, logging, os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from prometheus_fastapi_instrumentator import Instrumentator

from app.api.routes import router
from app.infra.db import init_db
from app.infra.messaging import iniciar_consumidor

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
logger = logging.getLogger("cell-pedidos")


def setup_telemetry():
    otlp_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://jaeger:4317")
    provider = TracerProvider()
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint)))
    trace.set_tracer_provider(provider)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_telemetry()
    await init_db()
    logger.info("DB initialized — célula Pedidos pronta")
    consumer_task = asyncio.create_task(iniciar_consumidor())
    yield
    consumer_task.cancel()
    try:
        await consumer_task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="PBC — Gestão de Pedidos",
    version="1.0.0",
    description="Packaged Business Capability: orquestra o ciclo de vida de pedidos via SAGA.",
    lifespan=lifespan,
)

# Prometheus metrics endpoint
Instrumentator().instrument(app).expose(app, endpoint="/metrics")

# OTEL auto-instrumentation
FastAPIInstrumentor.instrument_app(app)

app.include_router(router)


@app.get("/health", tags=["infra"])
async def health():
    return {"status": "ok", "cell": "pedidos", "version": "1.0.0"}
