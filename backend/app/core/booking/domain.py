"""Dominio de reservas: sesión de reserva y su máquina de estados.

El estado vive persistido por (tenant, session) — nunca en el contexto del LLM.
El prompt redacta; esta máquina decide qué se pregunta y cuándo se entrega el enlace.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time
from enum import StrEnum
from typing import Any


class BookingState(StrEnum):
    IDLE = "idle"
    COLLECTING = "collecting"
    CONFIRMING = "confirming"
    LINK_SENT = "link_sent"
    HANDOFF = "handoff"


@dataclass(frozen=True)
class BookingSession:
    tenant_id: str
    session_id: str
    state: BookingState = BookingState.IDLE
    party_size: int | None = None
    booking_date: date | None = None
    booking_time: time | None = None
    name: str | None = None
    contact: str | None = None
    handoff_reason: str | None = None
    stuck: int = 0  # intentos consecutivos sin reconocer el dato pedido
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def with_updates(self, **changes: Any) -> BookingSession:
        return replace(self, **changes, updated_at=datetime.now(UTC))

    @property
    def has_slots(self) -> bool:
        return any(v is not None for v in (self.party_size, self.booking_date, self.booking_time))
