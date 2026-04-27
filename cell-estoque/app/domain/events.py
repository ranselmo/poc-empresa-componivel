# ──────────────────────────────────────────────────────────────────
# Contratos de eventos de domínio compartilhados entre células.
# REGRA: nunca importe de outra célula — copie este arquivo.
# ──────────────────────────────────────────────────────────────────
from pydantic import BaseModel, Field
from uuid import UUID, uuid4
from datetime import datetime, timezone
from typing import Optional


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ── Publicados pela célula Pedidos ─────────────────────────────────

class ItemEvento(BaseModel):
    produto_id: UUID
    quantidade: int
    preco_unitario: float


class PedidoCriado(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    event_type: str = "PedidoCriado"
    pedido_id: UUID
    cliente_id: UUID
    itens: list[ItemEvento]
    valor_total: float
    timestamp: datetime = Field(default_factory=utcnow)


class PedidoConfirmado(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    event_type: str = "PedidoConfirmado"
    pedido_id: UUID
    cliente_id: UUID
    valor_total: float
    timestamp: datetime = Field(default_factory=utcnow)


class PedidoCancelado(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    event_type: str = "PedidoCancelado"
    pedido_id: UUID
    motivo: str
    timestamp: datetime = Field(default_factory=utcnow)


# ── Publicados pela célula Estoque ─────────────────────────────────

class EstoqueReservado(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    event_type: str = "EstoqueReservado"
    pedido_id: UUID
    itens_reservados: list[ItemEvento]
    timestamp: datetime = Field(default_factory=utcnow)


class EstoqueInsuficiente(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    event_type: str = "EstoqueInsuficiente"
    pedido_id: UUID
    produto_id: UUID
    quantidade_solicitada: int
    quantidade_disponivel: int
    timestamp: datetime = Field(default_factory=utcnow)


# ── Publicados pela célula Notificações ────────────────────────────

class NotificacaoEnviada(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    event_type: str = "NotificacaoEnviada"
    destinatario_id: UUID
    tipo: str   # "PEDIDO_CONFIRMADO" | "PEDIDO_CANCELADO"
    canal: str  # "email" | "sms"
    timestamp: datetime = Field(default_factory=utcnow)
