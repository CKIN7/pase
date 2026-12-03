"""Liveness y readiness.

Readiness comprueba solo lo que la configuración declara necesario. En desarrollo no
exigimos Qdrant para poder arrancar la API sola; en producción sí.
"""

from __future__ import annotations

from typing import Annotated

import httpx
import structlog
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app import __version__
from app.api.deps import get_deps
from app.deps import Deps

log = structlog.get_logger(__name__)

router = APIRouter()

_OK = "ok"
_SKIPPED = "skipped"
_DEGRADED_VALUES = {"unreachable", "error"}


@router.get("")
async def liveness() -> dict[str, str]:
    return {"status": _OK, "version": __version__}


async def _check_qdrant(base_url: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            response = await client.get(f"{base_url.rstrip('/')}/readyz")
    except httpx.HTTPError:
        return "unreachable"
    return _OK if response.status_code == 200 else f"status_{response.status_code}"


@router.get("/ready")
async def readiness(deps: Annotated[Deps, Depends(get_deps)]) -> JSONResponse:
    checks: dict[str, str] = {
        "llm": _OK if deps.llm.capabilities.streaming else "unsupported",
        "qdrant": _SKIPPED,
    }

    if deps.settings.is_prod:
        checks["qdrant"] = await _check_qdrant(deps.settings.qdrant_url)

    healthy = all(value in (_OK, _SKIPPED) for value in checks.values())
    if not healthy:
        log.warning("readiness.degraded", checks=checks)

    return JSONResponse(
        status_code=200 if healthy else 503,
        content={"status": _OK if healthy else "degraded", "checks": checks},
    )


@router.get("/privacy", summary="Qué guardamos y por cuánto tiempo (RGPD)")
async def privacy(deps: Annotated[Deps, Depends(get_deps)]) -> dict[str, object]:
    return {
        "assistant": "Pase es un asistente de IA del restaurante.",
        "data_stored": [
            {
                "what": "Reservas (nombre y contacto que tú escribes)",
                "why": "crear la reserva en el calendario del restaurante",
                "retention": "lo que marque el restaurante",
            },
            {
                "what": "Conversaciones con fines de auditoría de respuestas",
                "why": "verificar citas y mejorar el servicio",
                "retention": (
                    f"{deps.settings.trace_retention_days} días"
                    if deps.settings.enable_traces
                    else "no se guardan"
                ),
            },
        ],
        "no_cookies_tracking": True,
        "contacto": "escríbenos en el email del restaurante",
    }
