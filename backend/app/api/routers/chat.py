"""Endpoint de chat: traduce HTTP ↔ contrato y transmite eventos por SSE.

El router no piensa: crea el `InboundMessage`, delega en el orquestador y serializa.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator
from sse_starlette.sse import EventSourceResponse

from app.api.deps import get_deps
from app.core.contracts import InboundMessage, Locale
from app.deps import Deps

router = APIRouter()


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=64)
    locale: Locale = "es"

    @field_validator("text")
    @classmethod
    def _reject_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("el mensaje no puede estar vacío")
        return stripped


@router.post("/chat")
async def chat(
    request: Request,
    body: ChatRequest,
    deps: Annotated[Deps, Depends(get_deps)],
) -> EventSourceResponse:
    # Multi-tenant: lo resuelve el servidor. La cabecera X-Tenant (para el
    # widget embebido en cada dominio) solo vale si el directorio la conoce;
    # si no, caemos al tenant por defecto.
    header_tenant = request.headers.get("x-tenant", "").strip()
    tenant_id = deps.settings.default_tenant
    if header_tenant and deps.tenant_directory is not None:
        tenant_id = (
            header_tenant
            if deps.tenant_directory.get(header_tenant) is not None
            else deps.settings.default_tenant
        )

    inbound = InboundMessage(
        tenant_id=tenant_id,
        channel="web",
        text=body.text,
        locale=body.locale,
        **({"session_id": body.session_id} if body.session_id else {}),
    )

    async def event_stream() -> AsyncIterator[dict[str, Any]]:
        async for event in deps.orchestrator.stream_reply(inbound):
            yield {
                "event": event.type,
                "data": json.dumps(event.model_dump(mode="json"), ensure_ascii=False),
            }

    return EventSourceResponse(event_stream(), ping=15)
