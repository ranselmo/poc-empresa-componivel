"""
Fitness Function 3 — Teste de Contrato (Pilar 3)

Valida que as APIs das células respeitam os contratos OpenAPI definidos.
Executa no pipeline de CI/CD.
"""
import sys, asyncio, json
import httpx

BASE_URL = "http://localhost:80"

# ── Contratos esperados ─────────────────────────────────────────────

CONTRACTS = [
    {
        "cell": "pedidos",
        "name": "POST /pedidos cria pedido com campos obrigatórios",
        "method": "POST",
        "path": "/pedidos/",
        "body": {
            "cliente_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            "itens": [{
                "produto_id": "11111111-1111-1111-1111-111111111111",
                "quantidade": 1,
                "preco_unitario": 4999.90,
            }],
        },
        "expected_status": 201,
        "expected_fields": ["pedido_id", "status", "valor_total"],
    },
    {
        "cell": "pedidos",
        "name": "POST /pedidos sem itens retorna 422",
        "method": "POST",
        "path": "/pedidos/",
        "body": {"cliente_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "itens": []},
        "expected_status": 422,
        "expected_fields": [],
    },
    {
        "cell": "pedidos",
        "name": "GET /pedidos/inexistente retorna 404",
        "method": "GET",
        "path": "/pedidos/00000000-0000-0000-0000-000000000000",
        "body": None,
        "expected_status": 404,
        "expected_fields": [],
    },
    {
        "cell": "estoque",
        "name": "GET /estoque/ retorna lista de produtos",
        "method": "GET",
        "path": "/estoque/",
        "body": None,
        "expected_status": 200,
        "expected_fields": [],  # deve ser lista
        "expect_list": True,
    },
    {
        "cell": "estoque",
        "name": "GET /estoque/produto válido retorna campos obrigatórios",
        "method": "GET",
        "path": "/estoque/11111111-1111-1111-1111-111111111111",
        "body": None,
        "expected_status": 200,
        "expected_fields": ["id", "nome", "quantidade_disponivel", "preco"],
    },
    {
        "cell": "notificacoes",
        "name": "GET /notificacoes/ retorna lista",
        "method": "GET",
        "path": "/notificacoes/",
        "body": None,
        "expected_status": 200,
        "expected_fields": [],
        "expect_list": True,
    },
]


async def executar_contrato(client: httpx.AsyncClient, contrato: dict) -> tuple[bool, str]:
    url = f"{BASE_URL}{contrato['path']}"
    try:
        if contrato["method"] == "GET":
            r = await client.get(url, timeout=5.0)
        elif contrato["method"] == "POST":
            r = await client.post(url, json=contrato["body"], timeout=5.0)
        else:
            return False, f"Método não suportado: {contrato['method']}"
    except Exception as e:
        return False, f"Falha na requisição: {e}"

    # Verifica status
    if r.status_code != contrato["expected_status"]:
        return False, (
            f"Status esperado {contrato['expected_status']}, "
            f"recebido {r.status_code}"
        )

    # Verifica campos obrigatórios
    if contrato.get("expected_fields"):
        try:
            body = r.json()
        except Exception:
            return False, "Response body não é JSON válido"

        for field in contrato["expected_fields"]:
            if field not in body:
                return False, f"Campo obrigatório ausente na resposta: '{field}'"

    # Verifica se deve ser lista
    if contrato.get("expect_list"):
        try:
            body = r.json()
            if not isinstance(body, list):
                return False, f"Esperava lista, recebeu {type(body).__name__}"
        except Exception:
            return False, "Response body não é JSON válido"

    return True, "OK"


async def main() -> int:
    print("=" * 60)
    print("Fitness Function: Contratos de API")
    print("=" * 60)

    resultados = []
    async with httpx.AsyncClient() as client:
        for contrato in CONTRACTS:
            passou, msg = await executar_contrato(client, contrato)
            resultados.append((contrato, passou, msg))
            status = "PASS" if passou else "FAIL"
            print(f"  {status} [{contrato['cell']}] {contrato['name']}")
            if not passou:
                print(f"       Motivo: {msg}")

    falhas = [r for r in resultados if not r[1]]
    print()
    if falhas:
        print(f"RESULTADO: REPROVADO — {len(falhas)}/{len(CONTRACTS)} contrato(s) violado(s)")
        return 1
    else:
        print(f"RESULTADO: APROVADO — todos os {len(CONTRACTS)} contratos respeitados")
        return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
