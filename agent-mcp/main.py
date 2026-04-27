"""
Agente de IA com MCP — Pilar 4: Célula Inteligente

Este agente:
1. Expõe as capacidades das células como ferramentas MCP
2. Monitora a saúde do sistema autonomamente
3. Detecta anomalias e gera relatórios sem intervenção humana
4. Aceita comandos em linguagem natural via API HTTP
"""
import asyncio, os, json, logging, httpx
from datetime import datetime, timezone
from fastapi import FastAPI
from pydantic import BaseModel
import anthropic

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
logger = logging.getLogger("agent-mcp")

CELL_PEDIDOS_URL     = os.getenv("CELL_PEDIDOS_URL", "http://cell-pedidos:8000")
CELL_ESTOQUE_URL     = os.getenv("CELL_ESTOQUE_URL", "http://cell-estoque:8000")
CELL_NOTIFICACOES_URL = os.getenv("CELL_NOTIFICACOES_URL", "http://cell-notificacoes:8000")
PROMETHEUS_URL       = os.getenv("PROMETHEUS_URL", "http://prometheus:9090")
ANTHROPIC_API_KEY    = os.getenv("ANTHROPIC_API_KEY", "")

client_anthropic = anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)

# ── MCP Tools definition ────────────────────────────────────────────

MCP_TOOLS = [
    {
        "name": "criar_pedido",
        "description": "Cria um novo pedido na célula de Pedidos. Inicia o fluxo SAGA automaticamente.",
        "input_schema": {
            "type": "object",
            "properties": {
                "cliente_id": {"type": "string", "description": "UUID do cliente"},
                "itens": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "produto_id": {"type": "string"},
                            "quantidade": {"type": "integer"},
                            "preco_unitario": {"type": "number"},
                        },
                        "required": ["produto_id", "quantidade", "preco_unitario"],
                    },
                },
            },
            "required": ["cliente_id", "itens"],
        },
    },
    {
        "name": "consultar_pedido",
        "description": "Consulta o status atual de um pedido pelo ID.",
        "input_schema": {
            "type": "object",
            "properties": {"pedido_id": {"type": "string", "description": "UUID do pedido"}},
            "required": ["pedido_id"],
        },
    },
    {
        "name": "listar_pedidos",
        "description": "Lista os pedidos recentes do sistema.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "consultar_estoque",
        "description": "Consulta o estoque disponível de todos os produtos.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "repor_estoque",
        "description": "Repõe estoque de um produto específico.",
        "input_schema": {
            "type": "object",
            "properties": {
                "produto_id": {"type": "string"},
                "quantidade": {"type": "integer"},
            },
            "required": ["produto_id", "quantidade"],
        },
    },
    {
        "name": "listar_notificacoes",
        "description": "Lista as notificações enviadas pelo sistema.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "verificar_saude_sistema",
        "description": "Verifica a saúde de todas as células: health checks, métricas de latência e taxa de erros.",
        "input_schema": {"type": "object", "properties": {}},
    },
]


# ── Tool executors ──────────────────────────────────────────────────

async def executar_tool(name: str, inputs: dict) -> str:
    async with httpx.AsyncClient(timeout=10.0) as http:
        try:
            if name == "criar_pedido":
                r = await http.post(f"{CELL_PEDIDOS_URL}/pedidos/", json=inputs)
                return json.dumps(r.json(), ensure_ascii=False)

            elif name == "consultar_pedido":
                r = await http.get(f"{CELL_PEDIDOS_URL}/pedidos/{inputs['pedido_id']}")
                return json.dumps(r.json(), ensure_ascii=False)

            elif name == "listar_pedidos":
                r = await http.get(f"{CELL_PEDIDOS_URL}/pedidos/")
                return json.dumps(r.json(), ensure_ascii=False)

            elif name == "consultar_estoque":
                r = await http.get(f"{CELL_ESTOQUE_URL}/estoque/")
                return json.dumps(r.json(), ensure_ascii=False)

            elif name == "repor_estoque":
                r = await http.put(
                    f"{CELL_ESTOQUE_URL}/estoque/{inputs['produto_id']}/repor",
                    json={"quantidade": inputs["quantidade"]},
                )
                return json.dumps(r.json(), ensure_ascii=False)

            elif name == "listar_notificacoes":
                r = await http.get(f"{CELL_NOTIFICACOES_URL}/notificacoes/")
                return json.dumps(r.json(), ensure_ascii=False)

            elif name == "verificar_saude_sistema":
                return await _verificar_saude(http)

            else:
                return f"Tool desconhecida: {name}"

        except Exception as e:
            return f"Erro ao executar {name}: {str(e)}"


async def _verificar_saude(http: httpx.AsyncClient) -> str:
    resultados = {}
    cells = {
        "pedidos": CELL_PEDIDOS_URL,
        "estoque": CELL_ESTOQUE_URL,
        "notificacoes": CELL_NOTIFICACOES_URL,
    }
    for nome, url in cells.items():
        try:
            r = await http.get(f"{url}/health", timeout=3.0)
            resultados[nome] = {
                "status": "healthy" if r.status_code == 200 else "degraded",
                "http_status": r.status_code,
                "response_ms": round(r.elapsed.total_seconds() * 1000, 1),
            }
        except Exception as e:
            resultados[nome] = {"status": "unreachable", "error": str(e)}

    # Métricas do Prometheus
    try:
        r = await http.get(
            f"{PROMETHEUS_URL}/api/v1/query",
            params={"query": 'http_request_duration_seconds_p99{job=~"cell-.*"}'},
            timeout=5.0,
        )
        if r.status_code == 200:
            data = r.json().get("data", {}).get("result", [])
            for item in data:
                cell = item.get("metric", {}).get("job", "unknown")
                p99 = float(item.get("value", [0, 0])[1])
                if cell in resultados:
                    resultados[cell]["latency_p99_ms"] = round(p99 * 1000, 1)
    except Exception:
        pass

    return json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "cells": resultados,
        "overall": "healthy" if all(v.get("status") == "healthy" for v in resultados.values()) else "degraded",
    }, ensure_ascii=False, indent=2)


# ── Agentic loop ────────────────────────────────────────────────────

async def executar_agente(prompt: str, historico: list = None) -> str:
    """Executa o agente com function calling até completar a tarefa."""
    mensagens = (historico or []) + [{"role": "user", "content": prompt}]

    system = """Você é o Agente de Monitoramento da Empresa Componível Inteligente.
Você tem acesso a ferramentas MCP que permitem interagir com as células de negócio:
Pedidos, Estoque e Notificações.

Suas responsabilidades:
1. Responder perguntas sobre o estado do sistema
2. Executar ações de negócio (criar pedidos, repor estoque)
3. Diagnosticar problemas e sugerir ações corretivas
4. Monitorar a saúde das células autonomamente

Seja conciso, direto e sempre indique qual ferramenta usou e por quê.
Responda em português brasileiro."""

    max_iteracoes = 10
    for _ in range(max_iteracoes):
        response = await client_anthropic.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            system=system,
            tools=MCP_TOOLS,
            messages=mensagens,
        )

        if response.stop_reason == "end_turn":
            texto = " ".join(b.text for b in response.content if hasattr(b, "text"))
            return texto

        # Processa tool calls
        tool_results = []
        for bloco in response.content:
            if bloco.type == "tool_use":
                logger.info(f"Agente usando tool: {bloco.name} inputs={bloco.input}")
                resultado = await executar_tool(bloco.name, bloco.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": bloco.id,
                    "content": resultado,
                })

        mensagens.append({"role": "assistant", "content": response.content})
        mensagens.append({"role": "user", "content": tool_results})

    return "Agente atingiu limite de iterações."


# ── Monitor loop (Pillar 4 — autonomous monitoring) ─────────────────

monitor_log: list[dict] = []

async def loop_monitoramento():
    """Monitora o sistema a cada 60s e detecta anomalias."""
    await asyncio.sleep(30)  # aguarda células subirem
    logger.info("Loop de monitoramento autônomo iniciado")

    while True:
        try:
            resultado = await executar_agente(
                "Verifique a saúde de todas as células do sistema. "
                "Se alguma estiver degradada ou indisponível, diagnostique a causa "
                "e recomende a ação corretiva. Seja objetivo."
            )
            entrada = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "tipo": "monitoramento_autonomo",
                "resultado": resultado,
            }
            monitor_log.append(entrada)
            if len(monitor_log) > 100:
                monitor_log.pop(0)
            logger.info(f"Monitoramento: {resultado[:200]}...")
        except Exception as e:
            logger.error(f"Erro no loop de monitoramento: {e}", exc_info=True)

        await asyncio.sleep(60)


# ── FastAPI HTTP interface ──────────────────────────────────────────

app = FastAPI(title="Agente MCP — Empresa Componível Inteligente", version="1.0.0")


class PromptRequest(BaseModel):
    prompt: str
    historico: list = []


@app.post("/agente/executar")
async def executar(req: PromptRequest):
    resultado = await executar_agente(req.prompt, req.historico)
    return {"resultado": resultado, "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/agente/monitor-log")
async def ver_monitor_log():
    return {"entradas": monitor_log[-20:]}


@app.get("/agente/tools")
async def listar_tools():
    return {"tools": [{"name": t["name"], "description": t["description"]} for t in MCP_TOOLS]}


@app.get("/health")
async def health():
    return {"status": "ok", "service": "agent-mcp"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    if ANTHROPIC_API_KEY:
        asyncio.create_task(loop_monitoramento())
        logger.info("Agente MCP iniciado com monitoramento autônomo")
    else:
        logger.warning("ANTHROPIC_API_KEY não definida — agente em modo passivo")
    yield


from contextlib import asynccontextmanager
app.router.lifespan_context = lifespan
