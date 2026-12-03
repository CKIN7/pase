"""Orquestador: único punto donde se compone una respuesta.

Pipeline: retrieval híbrido → umbral → contexto acotado → LLM estructurado →
validador de citas → eventos. La garantía del producto (cero citas fuera de contexto,
"no consta" sin alucinar) vive aquí y en el validador, no en el prompt.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from uuid import uuid4

import structlog

from app.config import Settings
from app.core.booking import handoff as handoff_registry
from app.core.booking.flow import BookingFlow
from app.core.citations.validator import NO_CONSTA, ValidatedAnswer, validate_answer
from app.core.contracts import (
    ActionEvent,
    CitationEvent,
    DoneEvent,
    ErrorEvent,
    Event,
    HandoffEvent,
    InboundMessage,
    TokenEvent,
)
from app.core.errors import AppError
from app.core.ports.llm import LLMProvider
from app.core.ports.trace import TraceKind, TraceSink, TurnTrace
from app.core.prompts.loader import load_prompt, prompt_hash
from app.core.rag.answer_schema import AnswerOutput
from app.core.rag.context import build_context
from app.core.rag.domain import RetrievedChunk
from app.core.rag.retrieval import RetrievalEngine
from app.core.routing.router import IntentRouter

log = structlog.get_logger(__name__)

ANSWER_PROMPT_TASK = "answer"
ANSWER_PROMPT_VERSION = "v1.md"

_TOKENS_PER_EVENT = 4  # reduce eventos SSE sin perder sensación de streaming

# PR1: respuesta provisional mientras el flujo de reserva (PR2) no existe.
BOOKING_ACK = (
    "¡Encantado de apuntar tu reserva! En cuanto completemos el flujo te pido "
    "los detalles. De momento puedes reservar desde el calendario del restaurante."
)


@dataclass
class TurnResolution:
    """Un turno resuelto, sin capa de transporte: lo que la evaluación audita."""

    answer: str
    below_threshold: bool
    chunks: list[RetrievedChunk]  # el contexto enviado al modelo
    model_output: AnswerOutput | None  # lo que propuso el LLM, antes de validar
    validated: ValidatedAnswer | None


@dataclass
class Orchestrator:
    settings: Settings
    llm: LLMProvider
    retrieval: RetrievalEngine | None = None
    router: IntentRouter | None = None
    booking: BookingFlow | None = None
    # Multi-tenant: una factoría por tenant_id tiene precedencia sobre `booking`.
    booking_factory: Callable[[str], BookingFlow | None] | None = None
    # Trazas de auditoría (fase 6 PR 3): escritura best-effort del sink;
    # nunca tumba el turno.
    trace_sink: TraceSink | None = None
    _prompt: str = ""  # set en __post_init__
    prompt_hash: str = ""

    async def _record(self, trace: TurnTrace) -> None:
        if self.trace_sink is None:
            return
        try:
            await self.trace_sink.record(trace)
        except Exception:  # noqa: BLE001 - el sink nunca tumba un turno
            log.exception("turn.trace_sink_error", trace_id=trace.trace_id)

    def _trace(
        self,
        trace_id: str,
        message_id: str,
        inbound: InboundMessage,
        kind: TraceKind,
        answer: str,
        *,
        below_threshold: bool = False,
        citations: list[dict[str, str]] | None = None,
        removed_count: int = 0,
        error_code: str | None = None,
    ) -> TurnTrace:
        return TurnTrace(
            trace_id=trace_id,
            message_id=message_id,
            session_id=inbound.session_id,
            tenant_id=inbound.tenant_id,
            channel=inbound.channel,
            locale=inbound.locale,
            kind=kind,
            question=inbound.text,
            answer=answer,
            below_threshold=below_threshold,
            citations=citations or [],
            removed_citations=removed_count,
            error_code=error_code,
            prompt_hash=self.prompt_hash,
            model_label=f"{self.llm.name}:{self.llm.model}",
        )

    def _booking_for(self, tenant_id: str) -> BookingFlow | None:
        if self.booking_factory is not None:
            return self.booking_factory(tenant_id)
        return self.booking

    def __post_init__(self) -> None:
        self._prompt = load_prompt(ANSWER_PROMPT_TASK, ANSWER_PROMPT_VERSION)
        self.prompt_hash = prompt_hash(self._prompt)

    def _user_message(self, inbound: InboundMessage, context: str) -> str:
        parts = [f"[idioma={inbound.locale}] Pregunta del cliente: {inbound.text}"]
        if context:
            parts.append(f"Contexto recuperado:\n{context}")
        return "\n\n".join(parts)

    async def resolve(self, inbound: InboundMessage) -> TurnResolution:
        """Resuelve un turno completo: retrieval → LLM → validación.

        Sin eventos ni transporte: la capa de eventos (stream_reply) y la
        evaluación offline consumen esto. Propaga AppError; el borde decide.
        """

        # 1. Recuperación. Sin embeddings configurados, honestidad ante todo.
        if self.retrieval is None:
            return TurnResolution(
                answer=NO_CONSTA, below_threshold=True, chunks=[], model_output=None, validated=None
            )

        result = await self.retrieval.retrieve(inbound.tenant_id, inbound.text)

        # 2. Umbral: nada relevante → "no consta" sin llamar al LLM.
        if result.below_threshold or not result.chunks:
            return TurnResolution(
                answer=NO_CONSTA, below_threshold=True, chunks=[], model_output=None, validated=None
            )

        # 3. Contexto acotado + LLM estructurado.
        context = build_context(result.chunks, max_chunks=self._top_final())
        output = await self.llm.structured(
            system=self._prompt,
            user=self._user_message(inbound, context),
            schema_model=AnswerOutput,
        )

        # 4. Validación determinista.
        validated = validate_answer(output, result.chunks)
        return TurnResolution(
            answer=validated.answer,
            below_threshold=False,
            chunks=list(result.chunks),
            model_output=output,
            validated=validated,
        )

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
            # 0a. Reserva en marcha: los mensajes siguen el flujo aunque el
            # texto no suene a reserva ("Carmen" no contiene keywords).
            booking = self._booking_for(inbound.tenant_id)
            if booking is not None and booking.active_state(session_id):
                reply = await booking.handle(session_id, inbound.text)
                for piece in _chunk_text(reply.text, _TOKENS_PER_EVENT):
                    yield TokenEvent(text=piece)
                if reply.link:
                    yield ActionEvent(
                        kind="booking_link",
                        label="Completar la reserva en el calendario",
                        url=reply.link,
                    )
                if reply.wants_handoff:
                    info = (
                        handoff_registry.private_event()
                        if reply.handoff == "private_event"
                        else handoff_registry.group_size()
                    )
                    yield HandoffEvent(
                        reason=reply.handoff or info.reason,
                        contact_label=info.contact_label,
                        contact_url=info.contact_url,
                    )
                await self._record(
                    self._trace(
                        trace_id,
                        message_id,
                        inbound,
                        kind="handoff" if reply.wants_handoff else "booking",
                        answer=reply.text,
                    )
                )
                yield DoneEvent(message_id=message_id, trace_id=trace_id, session_id=session_id)
                log.info("turn.booking", trace_id=trace_id, state=reply.state.value)
                return

            # 0b. Encaminado: el encargado de sala decide a qué caso de uso va.
            if self.router is not None:
                intent = await self.router.classify(inbound.text, inbound.locale)
                if intent.intent == "complaint":
                    info = handoff_registry.complaint()
                    yield TokenEvent(text=info.message)
                    yield HandoffEvent(
                        reason=info.reason,
                        contact_label=info.contact_label,
                        contact_url=info.contact_url,
                    )
                    await self._record(
                        self._trace(
                            trace_id,
                            message_id,
                            inbound,
                            kind="handoff",
                            answer=info.message,
                        )
                    )
                    yield DoneEvent(message_id=message_id, trace_id=trace_id, session_id=session_id)
                    log.info("turn.handoff", trace_id=trace_id, reason="complaint")
                    return
                if intent.intent == "booking":
                    if booking is None:
                        # Sin flujo de reserva configurado: honesto, no improvisa.
                        yield TokenEvent(text=BOOKING_ACK)
                        await self._record(
                            self._trace(
                                trace_id,
                                message_id,
                                inbound,
                                kind="booking_ack",
                                answer=BOOKING_ACK,
                            )
                        )
                        yield DoneEvent(
                            message_id=message_id, trace_id=trace_id, session_id=session_id
                        )
                        log.info("turn.booking_ack", trace_id=trace_id)
                        return
                    reply = await booking.handle(session_id, inbound.text)
                    for piece in _chunk_text(reply.text, _TOKENS_PER_EVENT):
                        yield TokenEvent(text=piece)
                    if reply.link:
                        yield ActionEvent(
                            kind="booking_link",
                            label="Completar la reserva en el calendario",
                            url=reply.link,
                        )
                    if reply.wants_handoff:
                        yield HandoffEvent(
                            reason=reply.handoff or "booking",
                            contact_label="hablar con una persona del restaurante",
                            contact_url=None,
                        )
                        log.info("turn.handoff", trace_id=trace_id, reason=reply.handoff)
                    await self._record(
                        self._trace(
                            trace_id,
                            message_id,
                            inbound,
                            kind="handoff" if reply.wants_handoff else "booking",
                            answer=reply.text,
                        )
                    )
                    yield DoneEvent(message_id=message_id, trace_id=trace_id, session_id=session_id)
                    log.info("turn.booking", trace_id=trace_id, state=reply.state.value)
                    return

            resolution = await self.resolve(inbound)

            if resolution.below_threshold:
                log.info("turn.no_consta", trace_id=trace_id)
            elif resolution.validated and resolution.validated.unsupported:
                log.warning(
                    "turn.unsupported_claims",
                    trace_id=trace_id,
                    removed=resolution.validated.removed_citations,
                )

            for piece in _chunk_text(resolution.answer, _TOKENS_PER_EVENT):
                yield TokenEvent(text=piece)

            for citation in resolution.validated.citations if resolution.validated else []:
                chunk = next(
                    (c for c in resolution.chunks if c.chunk_id == citation.chunk_id),
                    None,
                )
                if chunk is not None:
                    yield CitationEvent(
                        chunk_id=chunk.chunk_id,
                        source=chunk.source,
                        section=chunk.section,
                        snippet=chunk.text[:280],
                    )

            shown_citations = []
            if resolution.validated and not resolution.below_threshold:
                for citation in resolution.validated.citations:
                    chunk = next(
                        (c for c in resolution.chunks if c.chunk_id == citation.chunk_id),
                        None,
                    )
                    if chunk is not None:
                        shown_citations.append(
                            {
                                "chunk_id": chunk.chunk_id,
                                "source": chunk.source,
                                "section": chunk.section or "",
                                "snippet": chunk.text[:280],
                            }
                        )
            await self._record(
                self._trace(
                    trace_id,
                    message_id,
                    inbound,
                    kind="rag",
                    answer=resolution.answer,
                    below_threshold=resolution.below_threshold,
                    citations=shown_citations,
                    # ValidatedAnswer.removed_citations es un recuento (int);
                    # el detalle por chunk lo reconstruye el propio registro.
                    removed_count=(
                        resolution.validated.removed_citations if resolution.validated else 0
                    ),
                )
            )
            yield DoneEvent(message_id=message_id, trace_id=trace_id, session_id=session_id)
            log.info(
                "turn.done",
                trace_id=trace_id,
                citations=len(resolution.validated.citations) if resolution.validated else 0,
                removed=resolution.validated.removed_citations if resolution.validated else 0,
                insufficient=resolution.validated.insufficient
                if resolution.validated
                else resolution.below_threshold,
            )
        except AppError as exc:
            log.warning("turn.provider_error", trace_id=trace_id, code=exc.code)
            await self._record(
                self._trace(
                    trace_id,
                    message_id,
                    inbound,
                    kind="error",
                    answer=exc.message,
                    error_code=exc.code,
                )
            )
            yield ErrorEvent(code=exc.code, message=exc.message, trace_id=trace_id)
        except Exception:  # noqa: BLE001 - el borde debe degradar, no tumbar el stream
            log.exception("turn.unexpected_error", trace_id=trace_id)
            await self._record(
                self._trace(
                    trace_id,
                    message_id,
                    inbound,
                    kind="error",
                    answer="Ha ocurrido un error inesperado.",
                    error_code="internal_error",
                )
            )
            yield ErrorEvent(
                code="internal_error",
                message="Ha ocurrido un error inesperado.",
                trace_id=trace_id,
            )

    def _top_final(self) -> int:
        if self.retrieval is None:
            return 6
        return self.retrieval._params.top_final  # noqa: SLF001 - mismo agregado


def _chunk_text(text: str, words_per_event: int) -> list[str]:
    words = text.split(" ")
    pieces = []
    for start in range(0, len(words), words_per_event):
        piece = " ".join(words[start : start + words_per_event])
        pieces.append(piece + " " if start + words_per_event < len(words) else piece)
    return pieces or [text]
