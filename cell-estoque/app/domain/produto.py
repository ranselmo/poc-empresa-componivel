from dataclasses import dataclass, field
from uuid import UUID, uuid4
from datetime import datetime, timezone


@dataclass
class Produto:
    id: UUID
    nome: str
    quantidade_disponivel: int
    preco: float
    atualizado_em: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def reservar(self, quantidade: int) -> bool:
        """Tenta reservar quantidade. Retorna True se bem-sucedido."""
        if quantidade <= 0:
            raise ValueError("Quantidade deve ser positiva")
        if self.quantidade_disponivel < quantidade:
            return False
        self.quantidade_disponivel -= quantidade
        self.atualizado_em = datetime.now(timezone.utc)
        return True

    def repor(self, quantidade: int) -> None:
        if quantidade <= 0:
            raise ValueError("Quantidade deve ser positiva")
        self.quantidade_disponivel += quantidade
        self.atualizado_em = datetime.now(timezone.utc)

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "nome": self.nome,
            "quantidade_disponivel": self.quantidade_disponivel,
            "preco": self.preco,
            "atualizado_em": self.atualizado_em.isoformat(),
        }
