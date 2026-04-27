from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from uuid import UUID

from app.infra.db import get_session, buscar_produto, salvar_produto, listar_produtos

router = APIRouter(prefix="/estoque", tags=["estoque"])


class ReporRequest(BaseModel):
    quantidade: int


@router.get("/")
async def listar():
    async with get_session() as session:
        produtos = await listar_produtos(session)
    return [p.to_dict() for p in produtos]


@router.get("/{produto_id}")
async def consultar(produto_id: UUID):
    async with get_session() as session:
        produto = await buscar_produto(produto_id, session)
    if produto is None:
        raise HTTPException(404, "Produto não encontrado")
    return produto.to_dict()


@router.put("/{produto_id}/repor")
async def repor(produto_id: UUID, req: ReporRequest):
    async with get_session() as session:
        produto = await buscar_produto(produto_id, session)
        if produto is None:
            raise HTTPException(404, "Produto não encontrado")
        produto.repor(req.quantidade)
        await salvar_produto(produto, session)
    return {"mensagem": f"Estoque reposto. Novo total: {produto.quantidade_disponivel}"}


@router.get("/health")
async def health():
    return {"status": "ok", "cell": "estoque"}
