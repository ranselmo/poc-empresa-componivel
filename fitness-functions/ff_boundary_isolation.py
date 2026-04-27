"""
Fitness Function 1 — Isolamento de Boundary (Pilar 3)

Verifica que nenhuma célula acessa diretamente o banco de dados de outra célula.
Executa em todo commit (fitness function atômica).
"""
import os, sys, ast, pathlib
from typing import Generator

ROOT = pathlib.Path(__file__).parent.parent

# Mapeamento célula → string de conexão proibida
BOUNDARY_RULES = {
    "cell-pedidos":      ["estoque123", "notif123", "db-estoque", "db-notificacoes"],
    "cell-estoque":      ["pedidos123", "notif123", "db-pedidos", "db-notificacoes"],
    "cell-notificacoes": ["pedidos123", "estoque123", "db-pedidos", "db-estoque"],
}

# DATABASE_URL de outra célula
CROSS_CELL_PATTERNS = [
    "asyncpg://pedidos:",
    "asyncpg://estoque:",
    "asyncpg://notificacoes:",
]


def iter_python_files(cell_dir: pathlib.Path) -> Generator[pathlib.Path, None, None]:
    for f in cell_dir.rglob("*.py"):
        if "__pycache__" not in str(f):
            yield f


def check_direct_db_access(cell: str, cell_dir: pathlib.Path) -> list[str]:
    violations = []
    forbidden = BOUNDARY_RULES.get(cell, [])

    for py_file in iter_python_files(cell_dir):
        content = py_file.read_text(errors="ignore")
        for pattern in forbidden:
            if pattern in content:
                violations.append(
                    f"VIOLATION [{cell}] {py_file.relative_to(ROOT)}: "
                    f"contém referência proibida '{pattern}'"
                )
    return violations


def check_cross_cell_imports(cell: str, cell_dir: pathlib.Path) -> list[str]:
    """Garante que células não importam módulos umas das outras."""
    violations = []
    other_cells = [c for c in BOUNDARY_RULES.keys() if c != cell]

    for py_file in iter_python_files(cell_dir):
        try:
            tree = ast.parse(py_file.read_text(errors="ignore"))
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                module = ""
                if isinstance(node, ast.ImportFrom) and node.module:
                    module = node.module
                elif isinstance(node, ast.Import):
                    module = ",".join(alias.name for alias in node.names)

                for other in other_cells:
                    cell_module = other.replace("-", "_")
                    if cell_module in module:
                        violations.append(
                            f"VIOLATION [{cell}] {py_file.relative_to(ROOT)}:{node.lineno}: "
                            f"import de outra célula '{module}'"
                        )
    return violations


def run() -> int:
    all_violations = []
    print("=" * 60)
    print("Fitness Function: Isolamento de Boundary")
    print("=" * 60)

    for cell in BOUNDARY_RULES:
        cell_dir = ROOT / cell
        if not cell_dir.exists():
            print(f"  SKIP {cell} (diretório não encontrado)")
            continue

        v1 = check_direct_db_access(cell, cell_dir)
        v2 = check_cross_cell_imports(cell, cell_dir)
        cell_violations = v1 + v2

        if cell_violations:
            all_violations.extend(cell_violations)
            print(f"  FAIL {cell}: {len(cell_violations)} violações")
            for v in cell_violations:
                print(f"    {v}")
        else:
            print(f"  PASS {cell}: boundary isolado")

    print()
    if all_violations:
        print(f"RESULTADO: REPROVADO — {len(all_violations)} violação(ões) de boundary")
        return 1
    else:
        print("RESULTADO: APROVADO — Todos os boundaries estão isolados")
        return 0


if __name__ == "__main__":
    sys.exit(run())
