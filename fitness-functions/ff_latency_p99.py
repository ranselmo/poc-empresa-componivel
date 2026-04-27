"""
Fitness Function 2 — Latência p99 (Pilar 3)

Executa um teste de carga rápido e falha se p99 > 200ms.
Roda no pipeline de CI/CD após deploy.
"""
import sys, time, statistics, asyncio, httpx, argparse

BASE_URL = "http://localhost:80"
P99_LIMIT_MS = 200
N_REQUESTS = 50
CONCURRENCY = 5


async def single_request(client: httpx.AsyncClient, url: str) -> float:
    start = time.perf_counter()
    try:
        r = await client.get(url, timeout=5.0)
        elapsed = (time.perf_counter() - start) * 1000
        return elapsed if r.status_code < 500 else 9999.0
    except Exception:
        return 9999.0


async def run_load_test(url: str, n: int, concurrency: int) -> list[float]:
    latencies = []
    async with httpx.AsyncClient() as client:
        sem = asyncio.Semaphore(concurrency)

        async def bounded(url):
            async with sem:
                return await single_request(client, url)

        tasks = [bounded(url) for _ in range(n)]
        latencies = await asyncio.gather(*tasks)
    return list(latencies)


def percentile(data: list[float], p: float) -> float:
    sorted_data = sorted(data)
    k = (len(sorted_data) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(sorted_data) - 1)
    return sorted_data[lo] + (sorted_data[hi] - sorted_data[lo]) * (k - lo)


async def check_endpoint(name: str, url: str) -> tuple[bool, dict]:
    print(f"\n  Testando {name}: {url}")
    latencies = await run_load_test(url, N_REQUESTS, CONCURRENCY)
    valid = [l for l in latencies if l < 9000]

    if not valid:
        print(f"    FAIL — todos os requests falharam")
        return False, {}

    p50 = percentile(valid, 50)
    p95 = percentile(valid, 95)
    p99 = percentile(valid, 99)
    avg = statistics.mean(valid)
    errors = len(latencies) - len(valid)

    stats = {"p50": p50, "p95": p95, "p99": p99, "avg": avg, "errors": errors, "total": len(latencies)}

    print(f"    p50={p50:.1f}ms  p95={p95:.1f}ms  p99={p99:.1f}ms  avg={avg:.1f}ms  errors={errors}/{len(latencies)}")

    passed = p99 <= P99_LIMIT_MS
    status = "PASS" if passed else "FAIL"
    print(f"    {status} — p99 {'<=' if passed else '>'} {P99_LIMIT_MS}ms (limite)")
    return passed, stats


async def main(base_url: str) -> int:
    endpoints = [
        ("GET /pedidos/ (listar)", f"{base_url}/pedidos/"),
        ("GET /estoque/ (consultar)", f"{base_url}/estoque/"),
        ("GET /notificacoes/ (listar)", f"{base_url}/notificacoes/"),
        ("GET /pedidos/health", f"{base_url}/pedidos/health"),
    ]

    print("=" * 60)
    print(f"Fitness Function: Latência p99 < {P99_LIMIT_MS}ms")
    print(f"Configuração: {N_REQUESTS} requests, concorrência={CONCURRENCY}")
    print("=" * 60)

    results = []
    for name, url in endpoints:
        passed, stats = await check_endpoint(name, url)
        results.append((name, passed, stats))

    failed = [r for r in results if not r[1]]
    print()
    if failed:
        print(f"RESULTADO: REPROVADO — {len(failed)}/{len(results)} endpoint(s) acima do limite")
        for name, _, _ in failed:
            print(f"  - {name}")
        return 1
    else:
        print(f"RESULTADO: APROVADO — todos os endpoints dentro do limite de {P99_LIMIT_MS}ms")
        return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=BASE_URL)
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.base_url)))
