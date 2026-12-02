"""Caso de uso: conversar hasta el enlace de reserva.

Orquesta: sesión persistida → extracción determinista → máquina de estados →
proveedor de agenda (link-only, ADR 0003). El LLM no participa aquí: extrae
valores (PR3) y redacta la respuesta del answer pipeline; la máquina decide.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date
from typing import Protocol

import structlog

from app.core.booking import handoff as handoff_registry
from app.core.booking import machine, rules
from app.core.booking.domain import BookingSession, BookingState
from app.core.booking.machine import SlotUpdates
from app.core.ports.booking_store import BookingSessionStore
from app.core.ports.scheduling import BookingRequest, SchedulingProvider

log = structlog.get_logger(__name__)

# Afirmaciones aceptadas como confirmación del resumen (determinista).
# Incluye las peticiones de envío del enlace ('envíamelo', 'dale'): solo tienen
# una lectura posible — aceptar. El resumen pregunta explícitamente por 'sí'.
_CONFIRM_RE = re.compile(
    r"^\s*(?:¡|!)*(s[ií]|vale|ok(?:ey)?|correcto|confirmo"
    r"|eso es|perfecto|de acuerdo|yes|sure"
    r"|env[ií]a(?:me)?lo|m[áa]nda(?:me)?lo|env[ií]ame|m[áa]ndame|dale)\b.*$",
    re.IGNORECASE,
)


class SlotExtractor(Protocol):
    """Extrae valores de slots de texto natural. Implementación determinista (PR3)."""

    def extract(self, text: str, wanted: list[str], primary: str | None = None) -> SlotUpdates: ...


def _confirmation(text: str) -> bool:
    return bool(_CONFIRM_RE.match(text))


@dataclass(frozen=True)
class BookingReply:
    text: str = ""  # pregunta, resumen o confirmación de envío
    link: str | None = None  # URL de Calendly si la hay
    handoff: str | None = None  # razón de derivación a humano
    state: BookingState = BookingState.IDLE

    @property
    def wants_handoff(self) -> bool:
        return self.handoff is not None


@dataclass
class BookingFlow:
    store: BookingSessionStore
    extractor: SlotExtractor
    scheduling: SchedulingProvider
    tenant_id: str = "demo"

    def _checked_updates(
        self, text: str, wanted: list[str], primary: str | None = None
    ) -> tuple[SlotUpdates, list[str]]:
        """Extrae y valida contra las reglas: lo bloqueado no entra en el slot."""

        updates = self.extractor.extract(text, wanted, primary)
        violations = rules.check(updates.party_size, updates.booking_date, updates.booking_time)
        blocked = {v.slot for v in violations}
        if blocked:
            updates = SlotUpdates(
                party_size=updates.party_size if "party_size" not in blocked else None,
                booking_date=updates.booking_date if "booking_date" not in blocked else None,
                booking_time=updates.booking_time if "booking_time" not in blocked else None,
                name=updates.name if "name" not in blocked else None,
                contact=updates.contact if "contact" not in blocked else None,
            )
        return updates, [v.message for v in violations]

    def _apply_stuck(
        self, previous: BookingSession, updates: SlotUpdates, outcome: machine.MachineOutcome
    ) -> tuple[machine.MachineOutcome, str | None]:
        """Cuenta intentos fallidos y prepara la explicación del rechazo.

        Repetir la pregunta en seco parece un bot colgado; el mensaje explica
        qué se esperaba y, al tercer intento, ofrece el contacto humano.
        """

        new_stuck = 0 if updates.non_empty() else previous.stuck + 1
        if new_stuck or previous.stuck:
            outcome = replace(outcome, session=outcome.session.with_updates(stuck=new_stuck))
        if not new_stuck:
            return outcome, None
        primary = self._missing_primary(outcome.session)
        reject = machine.REJECT_TEXT[primary]
        if new_stuck >= 3:
            reject = f"{reject} {handoff_registry.human_help().message}"
        return outcome, reject

    def _missing_primary(self, session: BookingSession) -> str:
        slot = machine._missing_slot(session)
        return slot if slot is not None else "party_size"

    async def handle(self, session_id: str, text: str) -> BookingReply:
        violations: list[str] = []
        reject: str | None = None
        stored = self.store.load(self.tenant_id, session_id)
        if stored is None or stored.state == BookingState.LINK_SENT:
            session = BookingSession(tenant_id=self.tenant_id, session_id=session_id)
            outcome = machine.start(session)
            # El primer mensaje ya puede traer datos ("mesa para 4 el sábado").
            wanted = self._wanted(session)
            updates, violations = self._checked_updates(
                text, wanted, primary=(wanted[0] if wanted else None)
            )
            if updates.non_empty():
                outcome = machine.advance(outcome.session, updates)
        else:
            session = stored
            if session.state == BookingState.HANDOFF:
                info = (
                    handoff_registry.private_event()
                    if session.handoff_reason == "private_event"
                    else handoff_registry.group_size()
                )
                return BookingReply(
                    text=info.message, handoff=info.reason, state=BookingState.HANDOFF
                )
            if session.state == BookingState.CONFIRMING:
                if _confirmation(text):
                    outcome = machine.confirm(session, confirmed=True)
                else:
                    outcome = machine.confirm(session, confirmed=False)
                    # Una corrección también aporta datos: se extraen a la vez.
                    updates = self.extractor.extract(text, self._wanted(outcome.session))
                    if updates.non_empty():
                        outcome = machine.advance(outcome.session, updates)
            else:
                wanted = self._wanted(session)
                updates, violations = self._checked_updates(
                    text, wanted, primary=(wanted[0] if wanted else None)
                )
                outcome = machine.advance(session, updates)
                if violations:
                    # La regla ya explica el rechazo: no acumula 'stuck'.
                    outcome = replace(outcome, session=outcome.session.with_updates(stuck=0))
                else:
                    outcome, reject = self._apply_stuck(session, updates, outcome)

        self.store.save(outcome.session)

        if violations:
            # La regla manda: el mensaje de la regla + la siguiente pregunta.
            violation_text = violations[0]
            followup = outcome.ask or outcome.summary
            return BookingReply(
                text=f"{violation_text} {followup}".strip(),
                state=outcome.session.state,
            )

        if outcome.handoff is not None:
            return BookingReply(
                text=outcome.handoff,
                handoff=outcome.handoff_reason,
                state=outcome.session.state,
            )

        if outcome.ready_for_link:
            return await self._send_link(outcome.session)

        if outcome.ask is not None:
            text_out = f"{reject} {outcome.ask}" if reject else outcome.ask
            return BookingReply(text=text_out, state=outcome.session.state)

        if outcome.summary is not None:
            # Fase 5: si la agenda es real (KalendMe), la hora pedida se
            # contrasta con el calendario ANTES del resumen — lo que confirma
            # el cliente existe. Fail closed: error de API → resumen normal.
            checked = await self._check_real_availability(outcome.session)
            if checked is not None:
                self.store.save(checked[0])
                return BookingReply(text=checked[1], state=BookingState.COLLECTING)
            return BookingReply(text=outcome.summary, state=outcome.session.state)

        return BookingReply(state=outcome.session.state)

    def active_state(self, session_id: str) -> BookingState | None:
        """Estado si hay una conversación de reserva en marcha (no recién enviada)."""

        stored = self.store.load(self.tenant_id, session_id)
        if stored is None or stored.state in {BookingState.IDLE, BookingState.LINK_SENT}:
            return None
        return stored.state

    def _wanted(self, session: BookingSession) -> list[str]:
        missing = [
            slot
            for slot in ("party_size", "booking_date", "booking_time", "name", "contact")
            if getattr(session, slot) is None
        ]
        return missing or ["party_size"]

    async def _check_real_availability(
        self, session: BookingSession
    ) -> tuple[BookingSession, str] | None:
        """La agenda real manda: si la hora pedida no existe, se re-pregunta.

        Devuelve (sesión con la hora anulada, mensaje con alternativas) solo
        cuando el proveedor da huecos reales y la hora pedida no está. En
        link_only (Calendly) o error de API devuelve None: el resumen sigue
        siendo la revisión humana de los datos, no de la disponibilidad.
        """

        if session.booking_time is None or session.booking_date is None:
            return None
        request = BookingRequest(
            tenant_id=session.tenant_id,
            party_size=session.party_size or 2,
            booking_date=session.booking_date,
            booking_time=session.booking_time,
            name=session.name,
            email=session.contact if session.contact and "@" in session.contact else None,
            phone=None if session.contact and "@" in session.contact else session.contact,
        )
        try:
            availability = await self.scheduling.availability(request)
        except Exception as exc:  # noqa: BLE001 - fail closed al resumen
            log.warning("booking.availability_error", error=str(exc))
            return None
        if availability.kind != "slots":
            return None

        # Coherencia: nunca ofrecemos un hueco que nuestras propias reglas
        # rechazarían (el link puede estar mal configurado en el proveedor).
        offered = sorted(
            slot.start
            for slot in availability.slots
            if slot.available
            and not rules.check(session.party_size, session.booking_date, slot.start)
        )
        if session.booking_time in offered:
            return None

        day_text = session.booking_date.strftime("%d/%m/%Y")
        time_text = session.booking_time.strftime("%H:%M")
        if offered:
            options = ", ".join(t.strftime("%H:%M") for t in offered)
            message = (
                f"A las {time_text} del {day_text} no tenemos mesa libre. "
                f"Huecos ese día: {options}. ¿Te va alguno?"
            )
        else:
            message = (
                f"El {day_text} no tenemos huecos: las reglas del restaurante "
                "aplican y el calendario no ofrece mesas ese día. ¿Probamos con "
                "otro día?"
            )
        updated = session.with_updates(booking_time=None, state=BookingState.COLLECTING)
        log.info(
            "booking.time_rejected_by_availability",
            tenant_id=session.tenant_id,
            session_id=session.session_id,
            requested=time_text,
            offered=len(offered),
        )
        return updated, message

    async def _send_link(self, session: BookingSession) -> BookingReply:
        booking_date = session.booking_date or date.today()
        contact = session.contact or ""
        request = BookingRequest(
            tenant_id=session.tenant_id,
            party_size=session.party_size or 2,
            booking_date=booking_date,
            booking_time=session.booking_time,
            name=session.name,
            email=contact if "@" in contact else None,
            phone=None if "@" in contact else (contact or None),
        )

        # Fase 5: si el proveedor tiene API, la reserva se crea aquí — el
        # cliente no sale del chat ni rellena formulario duplicado. None →
        # link-only (Calendly Free o avería del proveedor).
        confirmation = None
        try:
            confirmation = await self.scheduling.create_booking(request)
        except Exception as exc:  # noqa: BLE001 - fail closed al enlace
            log.warning("booking.create_booking_error", error=str(exc))
        if confirmation is not None:
            log.info(
                "booking.created",
                tenant_id=session.tenant_id,
                session_id=session.session_id,
                party_size=request.party_size,
                date=booking_date.isoformat(),
                provider=confirmation.provider,
                event_id=confirmation.event_id,
            )
            time_text = session.booking_time.strftime("%H:%M") if session.booking_time else ""
            contact_note = f" Te llega la confirmación a {request.email}." if request.email else ""
            return BookingReply(
                text=(
                    f"Reserva creada: mesa para {request.party_size} el "
                    f"{booking_date.strftime('%d/%m/%Y')} a las {time_text} a nombre "
                    f"de {session.name or 'ti'}.{contact_note}"
                ),
                state=BookingState.LINK_SENT,
            )

        availability = await self.scheduling.availability(request)
        if availability.kind == "unavailable":
            log.warning("booking.unexpected_availability", kind=availability.kind)
        link = await self.scheduling.booking_link(request)
        log.info(
            "booking.link_sent",
            tenant_id=session.tenant_id,
            session_id=session.session_id,
            party_size=session.party_size,
            date=booking_date.isoformat(),
        )
        return BookingReply(
            text=(
                "Aquí tienes el enlace con tus datos precargados: la reserva queda "
                "confirmada cuando la completes en el calendario del restaurante."
            ),
            link=link,
            state=BookingState.LINK_SENT,
        )
