"""
Fitness Function 4 — Chaos Engineering (Pilar 3)

Derruba uma célula e verifica que as outras continuam operando.
Demonstra o princípio Bulkhead da Arquitetura Baseada em Células.
"""
import sys, asyncio, subprocess, time
import httpx

BASE_URL = "http://localhost:80"


async def check_health(client: httpx.AsyncClient, path: str) -> bool:
    try:
        r = await client.get(f"{BASE_URL}{path}", timeout=3.0)
        return r.status_code == 200
    except Exception:
        return False


async def main() -> int:
    print("=" * 60)
    print("Fitness Function: Chaos Engineering — Blast Radius")
    print("=" * 60)
    print()

    async with httpx.AsyncClient() as client:
        # 1. Verifica que tudo está saudável
        print("[1/4] Verificando saúde inicial...")
        checks = {
            "pedidos":      await check_health(client, "/pedidos/health"),
            "estoque":      await check_health(client, "/estoque/health"),
            "notificacoes": await check_health(client, "/notificacoes/health"),
        }
        for name, ok in checks.items():
            print(f"  {'OK' if ok else 'DOWN'} {name}")

        if not all(checks.values()):
            print("\nFAIL — sistema não está saudável antes do teste")
            return 1

        # 2. Derruba a célula de Estoque
        print()
        print("[2/4] Derrubando célula de Estoque (simulando falha)...")
        subprocess.run(["docker", "stop", "cell-estoque"], capture_output=True)
        await asyncio.sleep(3)

        # 3. Verifica blast radius — Pedidos e Notificações devem continuar
        print()
        print("[3/4] Verificando blast radius...")
        print("  (Estoque deve estar DOWN, outros devem estar UP)")

        pedidos_ok    = await check_health(client, "/pedidos/health")
        estoque_ok    = await check_health(client, "/estoque/health")
        notif_ok      = await check_health(client, "/notificacoes/health")

        print(f"  {'OK' if pedidos_ok else 'DOWN'} pedidos (esperado: OK)")
        print(f"  {'OK' if not estoque_ok else 'STILL UP'} estoque (esperado: DOWN)")
        print(f"  {'OK' if notif_ok else 'DOWN'} notificacoes (esperado: OK)")

        blast_radius_contido = pedidos_ok and not estoque_ok and notif_ok

        # 4. Religa o Estoque
        print()
        print("[4/4] Religando célula de Estoque...")
        subprocess.run(["docker", "start", "cell-estoque"], capture_output=True)
        await asyncio.sleep(10)

        # Verifica recuperação
        estoque_recuperado = await check_health(client, "/estoque/health")
        print(f"  {'OK' if estoque_recuperado else 'FAIL'} estoque recuperado")

    print()
    if blast_radius_contido and estoque_recuperado:
        print("RESULTADO: APROVADO — Blast radius contido, célula recuperou automaticamente")
        print("  Princípio Bulkhead validado: falha em 1 célula não propagou para as outras")
        return 0
    else:
        print("RESULTADO: REPROVADO")
        if not blast_radius_contido:
            print("  Blast radius não contido — falha se propagou")
        if not estoque_recuperado:
            print("  Célula de Estoque não recuperou após reinício")
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
