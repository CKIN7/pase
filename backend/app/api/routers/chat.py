"""Endpoint de chat: traduce HTTP ↔ contrato y transmite eventos por SSE.

El router no piensa: crea el `InboundMessage`, delega en el orquestador y serializa.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends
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
    body: ChatRequest,
    deps: Annotated[Deps, Depends(get_deps)],
) -> EventSourceResponse:
    inbound = InboundMessage(
        tenant_id=deps.settings.default_tenant,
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
