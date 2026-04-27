from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from uuid import UUID, uuid4

from app.domain.pedido import Pedido, ItemPedido
from app.domain.events import PedidoCriado, ItemEvento
from app.infra.db import get_session, salvar_pedido, buscar_pedido, listar_pedidos
from app.infra.messaging import publicar_evento

router = APIRouter(prefix="/pedidos", tags=["pedidos"])


class ItemRequest(BaseModel):
    produto_id: UUID
    quantidade: int
    preco_unitario: float


class CriarPedidoRequest(BaseModel):
    cliente_id: UUID
    itens: list[ItemRequest]


class PedidoResponse(BaseModel):
    pedido_id: str
    status: str
    valor_total: float
    mensagem: str


@router.post("/", response_model=PedidoResponse, status_code=status.HTTP_201_CREATED)
async def criar_pedido(req: CriarPedidoRequest):
    """
    Cria um novo pedido (status PENDENTE) e publica PedidoCriado.
    A célula de Estoque irá reagir e reservar os itens.
    """
    try:
        itens = [ItemPedido(produto_id=i.produto_id, quantidade=i.quantidade,
                            preco_unitario=i.preco_unitario) for i in req.itens]
        pedido = Pedido(cliente_id=req.cliente_id, itens=itens)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    async with get_session() as session:
        await salvar_pedido(pedido, session)

    await publicar_evento(PedidoCriado(
        pedido_id=pedido.id,
        cliente_id=pedido.cliente_id,
        itens=[ItemEvento(produto_id=i.produto_id, quantidade=i.quantidade,
                          preco_unitario=i.preco_unitario) for i in pedido.itens],
        valor_total=pedido.valor_total,
    ))

    return PedidoResponse(
        pedido_id=str(pedido.id),
        status=pedido.status.value,
        valor_total=pedido.valor_total,
        mensagem="Pedido criado. Aguardando confirmação de estoque via SAGA.",
    )


@router.get("/{pedido_id}")
async def buscar_pedido_por_id(pedido_id: UUID):
    async with get_session() as session:
        pedido = await buscar_pedido(pedido_id, session)
    if pedido is None:
        raise HTTPException(status_code=404, detail="Pedido não encontrado")
    return pedido.to_dict()


@router.get("/")
async def listar(limit: int = 20):
    async with get_session() as session:
        pedidos = await listar_pedidos(session, limit=limit)
    return [p.to_dict() for p in pedidos]


@router.get("/health")
async def health():
    return {"status": "ok", "cell": "pedidos"}
