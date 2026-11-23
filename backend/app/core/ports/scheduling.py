"""Puerto de agenda.

`kind="link_only"` es un ciudadano de primera clase: el plan gratuito de Calendly no
permite consultar disponibilidad, y el sistema no debe afirmar que hay mesa.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time
from typing import Literal, Protocol

AvailabilityKind = Literal["link_only", "slots", "unavailable"]


@dataclass(frozen=True)
class BookingRequest:
    tenant_id: str
    party_size: int
    booking_date: date | None = None
    booking_time: time | None = None
    name: str | None = None
    email: str | None = None
    phone: str | None = None


@dataclass(frozen=True)
class Slot:
    start: time
    duration_minutes: int
    available: bool


@dataclass(frozen=True)
class AvailabilityResult:
    kind: AvailabilityKind
    url: str | None = None
    slots: list[Slot] = field(default_factory=list)
    note: str | None = None


class SchedulingProvider(Protocol):
    name: str

    async def availability(self, request: BookingRequest) -> AvailabilityResult: ...

    async def booking_link(self, request: BookingRequest) -> str: ...
