"""Máquina de estados de la reserva: qué se pregunta y cuándo se entrega el enlace.

Reglas duras (playbook rag.md §6):
- Se pregunta **solo** el dato que falta; nunca se inventa ni se asume.
- Antes del enlace, resumen completo con fecha en lenguaje natural.
- El bot nunca afirma disponibilidad: el proveedor entrega el enlace (ADR 0003).
- Grupos de 9+ derivan a una persona del restaurante (HANDOFF).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time

from app.core.booking import handoff as handoff_registry
from app.core.booking import params
from app.core.booking.domain import BookingSession, BookingState

_SLOT_ORDER = ("party_size", "booking_date", "booking_time", "name", "contact")

_QUESTIONS = {
    "party_size": "¿Para cuántas personas es la reserva?",
    "booking_date": "¿Para qué día?",
    "booking_time": "¿A qué hora?",
    "name": "¿A nombre de quién la pongo?",
    "contact": "¿Un teléfono o un email para enviarte el enlace de confirmación?",
}

GROUP_HANDOFF_NOTE = (
    "Para grupos de 9 a 20 personas se ofrece un menú cerrado con 48 horas de "
    "antelación: te paso con una persona del restaurante para coordinarlo."
)


@dataclass(frozen=True)
class SlotUpdates:
    """Valores extraídos del último mensaje (solo los reconocidos)."""

    party_size: int | None = None
    booking_date: date | None = None
    booking_time: time | None = None
    name: str | None = None
    contact: str | None = None

    def non_empty(self) -> dict[str, object]:
        return {k: v for k in _SLOT_ORDER if (v := getattr(self, k)) is not None}


@dataclass(frozen=True)
class MachineOutcome:
    session: BookingSession
    ask: str | None = None  # pregunta del siguiente dato que falta
    summary: str | None = None  # resumen antes de confirmar
    handoff: str | None = None  # mensaje de derivación, si toca
    handoff_reason: str | None = None  # tipo de derivación
    ready_for_link: bool = False


def _missing_slot(session: BookingSession) -> str | None:
    for slot in _SLOT_ORDER:
        if getattr(session, slot) is None:
            return slot
    return None


def _ask_for(slot: str) -> str:
    return _QUESTIONS[slot]


def _summary(session: BookingSession) -> str:
    date_text = session.booking_date.strftime("%d/%m/%Y") if session.booking_date else "—"
    time_text = session.booking_time.strftime("%H:%M") if session.booking_time else "—"
    return (
        f"Resumen de tu reserva: {date_text} a las {time_text}, "
        f"{session.party_size} personas, a nombre de {session.name}. "
        "Te voy a dar el enlace con estos datos precargados: la reserva queda "
        "confirmada cuando la completes en el calendario del restaurante."
    )


def start(session: BookingSession) -> MachineOutcome:
    """IDLE → COLLECTING: arranca pidiendo el primer dato que falte."""

    collecting = session.with_updates(state=BookingState.COLLECTING)
    slot = _missing_slot(collecting)
    return MachineOutcome(session=collecting, ask=_ask_for(slot) if slot else None)


def advance(session: BookingSession, updates: SlotUpdates) -> MachineOutcome:
    """Añade lo extraído del último mensaje y pide el siguiente dato que falte."""

    working = session.with_updates(state=BookingState.COLLECTING, **updates.non_empty())

    if working.party_size is not None and working.party_size >= params.GROUP_MIN_SIZE:
        # 9-20: menú cerrado de grupos (corpus). 21+: evento privado (salón).
        info = (
            handoff_registry.private_event()
            if working.party_size > 20
            else handoff_registry.group_size()
        )
        return MachineOutcome(
            session=working.with_updates(state=BookingState.HANDOFF, handoff_reason=info.reason),
            handoff=info.message,
            handoff_reason=info.reason,
        )

    missing = _missing_slot(working)
    if missing is not None:
        return MachineOutcome(session=working, ask=_ask_for(missing))

    confirming = working.with_updates(state=BookingState.CONFIRMING)
    return MachineOutcome(session=confirming, summary=_summary(confirming))


def confirm(session: BookingSession, confirmed: bool) -> MachineOutcome:
    """Desde CONFIRMING: sí → listo para el enlace; no → a corregir datos."""

    if not confirmed:
        collecting = session.with_updates(state=BookingState.COLLECTING)
        return MachineOutcome(
            session=collecting,
            ask="Sin problema: dime qué dato quieres cambiar (día, hora, personas o nombre).",
        )
    return MachineOutcome(
        session=session.with_updates(state=BookingState.LINK_SENT),
        ready_for_link=True,
    )
