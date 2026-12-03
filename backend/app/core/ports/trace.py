"""Puerto de trazas de turno (fase 6 PR 3).

El panel y la auditoría (regla 0 del playbook: respuestas auditables)
necesitan ver *qué se preguntó*, *qué respondió*, *qué citas respaldaban la
respuesta* y *qué citas se retiraron*. El core describe el turno; el
proveedor dice dónde se guarda (SQLite de dev, PostgreSQL en producción).
El sink nunca tumba un turno: es escritura best-effort.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal, Protocol

TraceKind = Literal["rag", "booking", "handoff", "booking_ack", "error"]


@dataclass(frozen=True)
class TurnTrace:
    trace_id: str
    message_id: str
    session_id: str
    tenant_id: str
    channel: str
    locale: str
    kind: TraceKind
    question: str
    answer: str
    below_threshold: bool
    # citas que se mostraron: [{chunk_id, source, section, snippet}]
    citations: list[dict[str, str]] = field(default_factory=list)
    # nº de citas que el validador retiró por no respaldarse en el contexto
    removed_citations: int = 0
    error_code: str | None = None
    prompt_hash: str = ""
    model_label: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class TraceSink(Protocol):
    async def record(self, trace: TurnTrace) -> None: ...
