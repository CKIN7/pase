"""Orquestador: único punto donde se compone una respuesta.

Fase 0: sin recuperación. Ya emite eventos y guarda `prompt_hash` en la traza, que es
el mecanismo que las fases siguientes reutilizan sin cambios.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from uuid import uuid4

import structlog

from app.config import Settings
from app.core.contracts import (
    DoneEvent,
    ErrorEvent,
    Event,
    InboundMessage,
    TokenEvent,
)
from app.core.errors import AppError
from app.core.ports.llm import LLMProvider, Message
from app.core.prompts.loader import load_prompt, prompt_hash

log = structlog.get_logger(__name__)

ANSWER_PROMPT_TASK = "answer"
ANSWER_PROMPT_VERSION = "v1-phase0.md"


@dataclass
class Orchestrator:
    settings: Settings
    llm: LLMProvider
    _prompt: str = field(init=False, repr=False)
    prompt_hash: str = field(init=False)

    def __post_init__(self) -> None:
        self._prompt = load_prompt(ANSWER_PROMPT_TASK, ANSWER_PROMPT_VERSION)
        self.prompt_hash = prompt_hash(self._prompt)

    def _messages(self, inbound: InboundMessage) -> list[Message]:
        return [
            Message(role="system", content=self._prompt),
            Message(role="user", content=f"[idioma={inbound.locale}] {inbound.text}"),
        ]

    async def stream_reply(self, inbound: InboundMessage) -> AsyncIterator[Event]:
        trace_id = uuid4().hex
        session_id = inbound.session_id
        message_id = uuid4().hex

        log.info(
            "turn.start",
            trace_id=trace_id,
            tenant_id=inbound.tenant_id,
            session_id=session_id,
            channel=inbound.channel,
            locale=inbound.locale,
            prompt_hash=self.prompt_hash,
            model=f"{self.llm.name}:{self.llm.model}",
        )

        try:
            async for token in self.llm.stream(self._messages(inbound)):
                yield TokenEvent(text=token)
        except AppError as exc:
            log.warning("turn.provider_error", trace_id=trace_id, code=exc.code)
            yield ErrorEvent(code=exc.code, message=exc.message, trace_id=trace_id)
            return
        except Exception:  # noqa: BLE001 - el borde debe degradar, no tumbar el stream
            log.exception("turn.unexpected_error", trace_id=trace_id)
            yield ErrorEvent(
                code="internal_error",
                message="Ha ocurrido un error inesperado.",
                trace_id=trace_id,
            )
            return

        yield DoneEvent(message_id=message_id, trace_id=trace_id, session_id=session_id)
        log.info("turn.done", trace_id=trace_id, session_id=session_id)
