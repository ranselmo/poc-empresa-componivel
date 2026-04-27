import os
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import String, Float, JSON, DateTime, text
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from app.domain.pedido import Pedido, ItemPedido, StatusPedido

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://pedidos:pedidos123@localhost:5433/pedidos")

engine = create_async_engine(DATABASE_URL, echo=False, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class PedidoModel(Base):
    __tablename__ = "pedidos"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    cliente_id: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="PENDENTE")
    valor_total: Mapped[float] = mapped_column(Float, nullable=False)
    itens: Mapped[dict] = mapped_column(JSON, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@asynccontextmanager
async def get_session():
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def pedido_to_model(pedido: Pedido) -> PedidoModel:
    return PedidoModel(
        id=str(pedido.id),
        cliente_id=str(pedido.cliente_id),
        status=pedido.status.value,
        valor_total=pedido.valor_total,
        itens=[
            {"produto_id": str(i.produto_id), "quantidade": i.quantidade, "preco_unitario": i.preco_unitario}
            for i in pedido.itens
        ],
        criado_em=pedido.criado_em,
        atualizado_em=pedido.atualizado_em,
    )


def model_to_pedido(model: PedidoModel) -> Pedido:
    itens = [
        ItemPedido(
            produto_id=UUID(i["produto_id"]),
            quantidade=i["quantidade"],
            preco_unitario=i["preco_unitario"],
        )
        for i in model.itens
    ]
    p = Pedido(cliente_id=UUID(model.cliente_id), itens=itens, id=UUID(model.id))
    p.status = StatusPedido(model.status)
    p.criado_em = model.criado_em
    p.atualizado_em = model.atualizado_em
    return p


async def salvar_pedido(pedido: Pedido, session: AsyncSession) -> None:
    model = pedido_to_model(pedido)
    await session.merge(model)


async def buscar_pedido(pedido_id: UUID, session: AsyncSession) -> Pedido | None:
    model = await session.get(PedidoModel, str(pedido_id))
    if model is None:
        return None
    return model_to_pedido(model)


async def listar_pedidos(session: AsyncSession, limit: int = 50) -> list[Pedido]:
    from sqlalchemy import select
    result = await session.execute(
        select(PedidoModel).order_by(PedidoModel.criado_em.desc()).limit(limit)
    )
    return [model_to_pedido(m) for m in result.scalars().all()]
