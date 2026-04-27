import os
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import String, Float, Integer, DateTime, select
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from app.domain.produto import Produto

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://estoque:estoque123@localhost:5434/estoque")

engine = create_async_engine(DATABASE_URL, echo=False, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class ProdutoModel(Base):
    __tablename__ = "produtos"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    nome: Mapped[str] = mapped_column(String, nullable=False)
    quantidade_disponivel: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    preco: Mapped[float] = mapped_column(Float, nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await _seed_produtos()


async def _seed_produtos():
    """Popula produtos iniciais para a demo."""
    from uuid import UUID as _UUID
    seeds = [
        ("11111111-1111-1111-1111-111111111111", "Notebook Pro", 10, 4999.90),
        ("22222222-2222-2222-2222-222222222222", "Mouse Ergonômico", 50, 199.90),
        ("33333333-3333-3333-3333-333333333333", "Teclado Mecânico", 5, 599.90),
        ("44444444-4444-4444-4444-444444444444", "Monitor 4K", 0, 2499.90),  # sem estoque
    ]
    async with AsyncSessionLocal() as session:
        for pid, nome, qty, preco in seeds:
            existing = await session.get(ProdutoModel, pid)
            if existing is None:
                session.add(ProdutoModel(
                    id=pid, nome=nome,
                    quantidade_disponivel=qty, preco=preco,
                    atualizado_em=datetime.now(timezone.utc),
                ))
        await session.commit()


@asynccontextmanager
async def get_session():
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def to_domain(model: ProdutoModel) -> Produto:
    return Produto(id=UUID(model.id), nome=model.nome,
                   quantidade_disponivel=model.quantidade_disponivel,
                   preco=model.preco, atualizado_em=model.atualizado_em)


def to_model(produto: Produto) -> ProdutoModel:
    return ProdutoModel(id=str(produto.id), nome=produto.nome,
                        quantidade_disponivel=produto.quantidade_disponivel,
                        preco=produto.preco, atualizado_em=produto.atualizado_em)


async def buscar_produto(produto_id: UUID, session: AsyncSession) -> Produto | None:
    model = await session.get(ProdutoModel, str(produto_id))
    return to_domain(model) if model else None


async def salvar_produto(produto: Produto, session: AsyncSession) -> None:
    await session.merge(to_model(produto))


async def listar_produtos(session: AsyncSession) -> list[Produto]:
    result = await session.execute(select(ProdutoModel))
    return [to_domain(m) for m in result.scalars().all()]
