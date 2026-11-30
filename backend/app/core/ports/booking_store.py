"""Puerto de persistencia de sesiones de reserva.

Por (tenant, session): cada conversación lleva su máquina de estados independiente.
El estado NUNCA vive en el contexto del LLM.
"""

from __future__ import annotations

from typing import Protocol

from app.core.booking.domain import BookingSession


class BookingSessionStore(Protocol):
    def load(self, tenant_id: str, session_id: str) -> BookingSession | None: ...

    def save(self, session: BookingSession) -> None: ...
