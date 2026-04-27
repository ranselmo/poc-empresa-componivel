#!/usr/bin/env python3
"""Executa todas as fitness functions e reporta resultado consolidado."""
import sys, asyncio, subprocess, pathlib

ROOT = pathlib.Path(__file__).parent

FF_SEQUENCE = [
    ("Boundary Isolation", "ff_boundary_isolation.py"),
    ("Contract Tests",     "ff_contract_tests.py"),
    ("Latency p99",        "ff_latency_p99.py"),
]


def run_ff(script: str) -> int:
    result = subprocess.run(
        [sys.executable, str(ROOT / script)],
        capture_output=False,
    )
    return result.returncode


def main() -> int:
    print("╔══════════════════════════════════════════════════════════╗")
    print("║        SUITE DE FITNESS FUNCTIONS — PoC ECI              ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print()

    resultados = []
    for nome, script in FF_SEQUENCE:
        print(f"\n{'─'*60}")
        print(f"Executando: {nome}")
        print(f"{'─'*60}")
        rc = run_ff(script)
        resultados.append((nome, rc == 0))

    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║                    RESUMO FINAL                          ║")
    print("╚══════════════════════════════════════════════════════════╝")
    for nome, passou in resultados:
        status = "✓ PASS" if passou else "✗ FAIL"
        print(f"  {status}  {nome}")

    falhas = [n for n, p in resultados if not p]
    print()
    if falhas:
        print(f"SUITE: REPROVADA — {len(falhas)} fitness function(s) falharam")
        return 1
    else:
        print("SUITE: APROVADA — Arquitetura em conformidade")
        return 0


if __name__ == "__main__":
    sys.exit(main())
