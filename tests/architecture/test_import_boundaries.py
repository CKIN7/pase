"""Regla de arquitectura verificada, no confiada.

`core/` no puede importar SDKs, frameworks HTTP ni ORM. Si esta prueba falla, la
dirección de dependencias se rompió y con ella la promesa de cambiar de proveedor.
"""

from __future__ import annotations

import ast
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parents[2] / "backend" / "app" / "core"

FORBIDDEN_PREFIXES = (
    "fastapi",
    "starlette",
    "uvicorn",
    "google",
    "openai",
    "anthropic",
    "httpx",
    "requests",
    "qdrant_client",
    "sqlalchemy",
    "alembic",
    "app.providers",
    "app.api",
    "app.deps",
    "app.bootstrap",
)


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module)
    return modules


def _core_files() -> list[Path]:
    return sorted(CORE_DIR.rglob("*.py"))


def test_core_files_exist() -> None:
    assert _core_files(), f"no se encontraron módulos en {CORE_DIR}"


def test_core_does_not_import_infrastructure() -> None:
    violations: list[str] = []

    for path in _core_files():
        for module in _imported_modules(path):
            if module.startswith(FORBIDDEN_PREFIXES):
                violations.append(f"{path.relative_to(CORE_DIR)} importa '{module}'")

    assert not violations, "dependencia invertida en core/:\n" + "\n".join(violations)
