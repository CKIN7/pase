"""Panel de trazas (fase 6 PR 3).

`/api/traces` lista los últimos turnos (JSON) y `/admin/traces` sirve la
vista mínima: sin framework de front, la decisión la audita el propio HTML.
Auth/roles llegan con el PR de RGPD y limpieza.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse

from app.api.deps import get_deps
from app.deps import Deps

router = APIRouter()


def _panel_html() -> str:
    panel = Path(__file__).parent / "templates" / "traces_panel.html"
    return panel.read_text(encoding="utf-8")


@router.get("", summary="Últimos turnos registrados")
async def list_traces(
    deps: Annotated[Deps, Depends(get_deps)],
    tenant: str = Query(default=None),
    kind: str = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    if deps.trace_store is None:
        return {"traces": []}
    rows = deps.trace_store.list_traces(tenant_id=tenant, kind=kind, limit=limit)
    return {
        "traces": [
            {**row, "citations_count": _citations_count(deps, row["trace_id"])} for row in rows
        ]
    }


def _citations_count(deps: Deps, trace_id: str) -> int:
    detail = deps.trace_store.get_trace(trace_id) if deps.trace_store else None
    return len((detail or {}).get("citations", []))


@router.get("/view", response_class=HTMLResponse, include_in_schema=False)
async def panel() -> HTMLResponse:
    return HTMLResponse(_panel_html())


@router.get("/{trace_id}", summary="Detalle completo de una traza")
async def trace_detail(
    trace_id: str,
    deps: Annotated[Deps, Depends(get_deps)],
) -> dict[str, Any]:
    if deps.trace_store is None:
        return {"error": {"code": "no_traces", "message": "Trazas no activas."}}
    detail = deps.trace_store.get_trace(trace_id)
    if detail is None:
        return {"error": {"code": "not_found", "message": "Traza no encontrada."}}
    return detail
