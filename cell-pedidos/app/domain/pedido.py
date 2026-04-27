from dataclasses import dataclass, field
from enum import Enum
from uuid import UUID, uuid4
from datetime import datetime, timezone


class StatusPedido(str, Enum):
    PENDENTE   = "PENDENTE"
    CONFIRMADO = "CONFIRMADO"
    CANCELADO  = "CANCELADO"


@dataclass
class ItemPedido:
    produto_id: UUID
    quantidade: int
    preco_unitario: float

    def __post_init__(self):
        if self.quantidade <= 0:
            raise ValueError("Quantidade deve ser positiva")
        if self.preco_unitario <= 0:
            raise ValueError("Preço deve ser positivo")


@dataclass
class Pedido:
    cliente_id: UUID
    itens: list[ItemPedido]
    id: UUID = field(default_factory=uuid4)
    status: StatusPedido = StatusPedido.PENDENTE
    criado_em: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    atualizado_em: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self):
        if not self.itens:
            raise ValueError("Pedido deve ter ao menos um item")

    @property
    def valor_total(self) -> float:
        return round(sum(i.quantidade * i.preco_unitario for i in self.itens), 2)

    def confirmar(self) -> None:
        if self.status != StatusPedido.PENDENTE:
            raise ValueError(f"Não é possível confirmar pedido com status {self.status}")
        self.status = StatusPedido.CONFIRMADO
        self.atualizado_em = datetime.now(timezone.utc)

    def cancelar(self) -> None:
        if self.status == StatusPedido.CONFIRMADO:
            raise ValueError("Pedido já confirmado não pode ser cancelado diretamente")
        self.status = StatusPedido.CANCELADO
        self.atualizado_em = datetime.now(timezone.utc)

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "cliente_id": str(self.cliente_id),
            "status": self.status.value,
            "valor_total": self.valor_total,
            "itens": [
                {
                    "produto_id": str(i.produto_id),
                    "quantidade": i.quantidade,
                    "preco_unitario": i.preco_unitario,
                }
                for i in self.itens
            ],
            "criado_em": self.criado_em.isoformat(),
            "atualizado_em": self.atualizado_em.isoformat(),
        }
