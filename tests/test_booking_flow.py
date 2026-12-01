"""La máquina de reserva y su flujo completo (con fakes de extractor y agenda)."""

from datetime import date, time
from pathlib import Path
from typing import Any

import pytest

from app.core.booking import machine
from app.core.booking.domain import BookingSession, BookingState
from app.core.booking.flow import BookingFlow
from app.core.booking.machine import SlotUpdates
from app.core.ports.scheduling import AvailabilityResult, BookingRequest

# ------------------------------------------------------------------ máquina


def test_start_asks_the_first_missing_slot() -> None:
    session = BookingSession(tenant_id="demo", session_id="s1")

    outcome = machine.start(session)

    assert outcome.ask == "¿Para cuántas personas es la reserva?"
    assert outcome.session.state == BookingState.COLLECTING


def test_advance_asks_only_the_next_missing_slot() -> None:
    session = BookingSession(tenant_id="demo", session_id="s1", party_size=4)

    outcome = machine.advance(session, SlotUpdates(booking_date=date(2026, 12, 5)))

    assert outcome.ask == "¿A qué hora?"
    assert outcome.session.booking_date == date(2026, 12, 5)


def test_advance_never_reasks_collected_slots() -> None:
    session = BookingSession(
        tenant_id="demo",
        session_id="s1",
        party_size=4,
        booking_date=date(2026, 12, 5),
        booking_time=time(20, 0),
    )

    outcome = machine.advance(session, SlotUpdates(name="Carmen"))

    assert outcome.ask == "¿Un teléfono o un email para enviarte el enlace de confirmación?"
    assert outcome.session.name == "Carmen"


def test_all_slots_filled_shows_summary_and_confirms() -> None:
    session = BookingSession(
        tenant_id="demo",
        session_id="s1",
        party_size=4,
        booking_date=date(2026, 12, 5),
        booking_time=time(20, 0),
        name="Carmen",
        contact="910000000",
    )

    outcome = machine.advance(session, SlotUpdates())

    assert outcome.session.state == BookingState.CONFIRMING
    assert outcome.summary is not None
    assert "05/12/2026" in outcome.summary and "20:00" in outcome.summary
    assert outcome.ask is None


def test_confirm_confirmed_is_ready_for_link() -> None:
    session = BookingSession(
        tenant_id="demo",
        session_id="s1",
        state=BookingState.CONFIRMING,
        party_size=4,
        booking_date=date(2026, 12, 5),
        booking_time=time(20, 0),
        name="Carmen",
        contact="910000000",
    )

    outcome = machine.confirm(session, confirmed=True)

    assert outcome.ready_for_link
    assert outcome.session.state == BookingState.LINK_SENT


def test_confirm_declined_asks_what_to_change() -> None:
    session = BookingSession(tenant_id="demo", session_id="s1", state=BookingState.CONFIRMING)

    outcome = machine.confirm(session, confirmed=False)

    assert not outcome.ready_for_link
    assert outcome.session.state == BookingState.COLLECTING
    assert outcome.ask is not None and "cambiar" in outcome.ask.lower()


# ----------------------------------------------------------- reglas de grupo


def test_group_of_nine_handoffs_instead_of_online_booking() -> None:
    session = BookingSession(tenant_id="demo", session_id="s1")

    outcome = machine.advance(session, SlotUpdates(party_size=9))

    assert outcome.session.state == BookingState.HANDOFF
    assert outcome.handoff is not None
    assert "48 horas" in outcome.handoff  # la regla literal del corpus
    assert outcome.ready_for_link is False


def test_group_of_eight_is_still_online() -> None:
    session = BookingSession(tenant_id="demo", session_id="s1")

    outcome = machine.advance(session, SlotUpdates(party_size=8))

    assert outcome.session.state == BookingState.COLLECTING
    assert outcome.handoff is None


# ---------------------------------------------------------------------- flow


class FakeStore:
    def __init__(self) -> None:
        self.sessions: dict[tuple[str, str], BookingSession] = {}

    def load(self, tenant_id: str, session_id: str) -> BookingSession | None:
        return self.sessions.get((tenant_id, session_id))

    def save(self, session: BookingSession) -> None:
        self.sessions[(session.tenant_id, session.session_id)] = session


class ScriptedExtractor:
    """Extrae según script: cada texto consumido avanza un paso."""

    def __init__(self, script: list[SlotUpdates]) -> None:
        self._script = list(script)
        self._i = 0

    def extract(self, text: str, wanted: list[str], primary: str | None = None) -> SlotUpdates:
        updates = self._script[self._i] if self._i < len(self._script) else SlotUpdates()
        self._i += 1
        return updates


class FakeScheduling:
    name = "fake-calendly"

    async def availability(self, request: BookingRequest) -> AvailabilityResult:
        return AvailabilityResult(kind="link_only", url="https://calendly.example", note=None)

    async def booking_link(self, request: BookingRequest) -> str:
        return "https://calendly.example/reserva?name=Carmen"

    async def create_booking(self, request: BookingRequest) -> Any:
        return None  # link-only: sin API


def _flow(script: list[SlotUpdates]) -> BookingFlow:
    return BookingFlow(
        store=FakeStore(),
        extractor=ScriptedExtractor(script),
        scheduling=FakeScheduling(),
        tenant_id="demo",
    )


@pytest.mark.asyncio
async def test_full_conversation_reaches_the_link() -> None:
    flow = _flow(
        [
            SlotUpdates(),  # "Quiero reservar mesa": saludo sin datos
            SlotUpdates(party_size=4),
            SlotUpdates(booking_date=date(2026, 12, 5)),
            SlotUpdates(booking_time=time(20, 0)),
            SlotUpdates(name="Carmen"),
            SlotUpdates(contact="carmen@example.com"),
            SlotUpdates(),
        ]
    )

    r1 = await flow.handle("sess1", "Quiero reservar mesa")  # arranque: pide personas
    r2 = await flow.handle("sess1", "4 personas")
    r3 = await flow.handle("sess1", "el sábado 5 de diciembre")
    r4 = await flow.handle("sess1", "a las 20:00")
    r5 = await flow.handle("sess1", "a nombre de Carmen")
    r6 = await flow.handle("sess1", "carmen@example.com")
    r7 = await flow.handle("sess1", "sí, perfecto")

    assert "personas" in r1.text
    assert "día" in r2.text
    assert "hora" in r3.text
    assert "nombre" in r4.text
    assert "teléfono o un email" in r5.text
    assert r6.state == BookingState.CONFIRMING
    assert "Resumen" in r6.text and "05/12/2026" in r6.text
    assert r7.link is not None
    assert r7.state == BookingState.LINK_SENT
    # La reserva nunca afirma disponibilidad: el copy lo dice.
    assert "confirmada cuando la completes" in r7.text


@pytest.mark.asyncio
async def test_session_survives_across_instances() -> None:
    store = FakeStore()
    flow = BookingFlow(
        store=store,
        extractor=ScriptedExtractor([SlotUpdates(party_size=4)]),
        scheduling=FakeScheduling(),
    )

    await flow.handle("sess1", "mesa para 4")
    # Nueva instancia del flow (otro request/worker) con el mismo store.
    flow2 = BookingFlow(
        store=store,
        extractor=ScriptedExtractor([SlotUpdates()]),
        scheduling=FakeScheduling(),
    )
    reply = await flow2.handle("sess1", "¿sigue mi reserva?")

    assert reply.state == BookingState.COLLECTING
    # La sesión persistida recuerda party_size: pregunta el siguiente dato.
    # Un mensaje sin dato explicado no re-pregunta en seco: explica el rechazo.
    assert "¿Para qué día?" in reply.text
    assert "No reconozco eso como un día" in reply.text


@pytest.mark.asyncio
async def test_group_flow_never_sends_a_link() -> None:
    flow = _flow([SlotUpdates(party_size=12)])

    reply = await flow.handle("sess1", "mesa para 12 personas")

    assert reply.wants_handoff
    assert reply.link is None


# ------------------------------------------------ integración con extractor real


@pytest.mark.asyncio
async def test_real_extractor_fills_slots_from_natural_language() -> None:
    from app.core.booking.extractor import DeterministicExtractor

    store = FakeStore()
    flow = BookingFlow(
        store=store,
        extractor=DeterministicExtractor(),
        scheduling=FakeScheduling(),
        tenant_id="demo",
    )

    await flow.handle("sess9", "mesa para 4")
    await flow.handle("sess9", "el viernes a las 21")
    await flow.handle("sess9", "a nombre de Carmen")

    session = store.load("demo", "sess9")
    assert session.party_size == 4
    assert session.booking_date is not None and session.booking_date.weekday() == 4
    assert session.booking_time == time(21, 0)
    assert session.name == "Carmen"


@pytest.mark.asyncio
async def test_rule_violation_blocks_the_slot_and_explains() -> None:
    from app.core.booking.extractor import DeterministicExtractor

    store = FakeStore()
    flow = BookingFlow(
        store=store,
        extractor=DeterministicExtractor(),
        scheduling=FakeScheduling(),
        tenant_id="demo",
    )

    await flow.handle("sess10", "mesa para 4")
    # 23:30 está fuera de los servicios: la regla lo bloquea y explica.
    reply = await flow.handle("sess10", "a las 23:30")

    assert "22:00" in reply.text
    session = store.load("demo", "sess10")
    assert session.booking_time is None  # el valor inválido no entró


# ------------------------------------------------- handoff con contacto del corpus


def test_group_handoff_contact_matches_corpus() -> None:
    from app.core.booking import handoff

    corpus = Path(__file__).resolve().parents[1] / "corpus" / "es" / "grupos-y-eventos.md"
    text = corpus.read_text(encoding="utf-8")
    info = handoff.group_size()

    # El contacto del registro sigue vivo en el corpus (fuente de verdad).
    assert handoff.GROUP_EMAIL in text
    flat = " ".join(text.split())
    assert "nueve a veinte personas" in flat
    assert "cuarenta y ocho horas de antelación" in flat
    assert handoff.GROUP_EMAIL in info.message
    assert info.contact_url == "mailto:" + handoff.GROUP_EMAIL


def test_private_event_handoff_matches_corpus() -> None:
    from app.core.booking import handoff

    corpus = Path(__file__).resolve().parents[1] / "corpus" / "es" / "grupos-y-eventos.md"
    text = corpus.read_text(encoding="utf-8")
    info = handoff.private_event()

    assert handoff.EVENTS_EMAIL in text
    assert "cuarenta personas" in text
    assert info.contact_url == "mailto:" + handoff.EVENTS_EMAIL


@pytest.mark.asyncio
async def test_party_over_twenty_handoffs_to_private_event() -> None:
    flow = _flow([SlotUpdates(party_size=25)])

    reply = await flow.handle("sess1", "celebración para 25 personas")

    assert reply.wants_handoff
    assert reply.handoff == "private_event"
    assert "cuarenta personas" in reply.text


@pytest.mark.asyncio
async def test_group_nine_to_twenty_handoffs_to_group_menu() -> None:
    flow = _flow([SlotUpdates(party_size=12)])

    reply = await flow.handle("sess1", "mesa para 12")

    assert reply.wants_handoff
    assert reply.handoff == "group_size"
    assert "48 horas" in reply.text


# ------------------------------------- capa A: confirmación y rechazos con cariño


def _real_flow() -> BookingFlow:
    """Flow con el extractor real: para los caminos de la capa A (UX)."""

    from app.core.booking.extractor import DeterministicExtractor

    return BookingFlow(
        store=FakeStore(),
        extractor=DeterministicExtractor(),
        scheduling=FakeScheduling(),
        tenant_id="demo",
    )


@pytest.mark.asyncio
async def test_enviamelo_confirms_after_summary() -> None:
    """'envíamelo' solo tiene una lectura: aceptar. No re-pregunta a ciegas."""

    flow = _real_flow()
    await flow.handle("sess1", "mesa para 4 el viernes a las 21:00 a nombre de Carmen, c@x.com")
    reply = await flow.handle("sess1", "enviamelo")

    assert reply.link is not None
    assert reply.state == BookingState.LINK_SENT


@pytest.mark.asyncio
async def test_dale_confirms_after_summary() -> None:
    flow = _real_flow()
    await flow.handle("sess1", "mesa para 4 el viernes a las 21:00 a nombre de Carmen, c@x.com")
    reply = await flow.handle("sess1", "dale")

    assert reply.link is not None


@pytest.mark.asyncio
async def test_summary_ends_with_a_closed_question() -> None:
    """El resumen dice qué se espera: 'sí' para el enlace, o qué cambiar."""

    flow = _real_flow()
    reply = await flow.handle(
        "sess1", "mesa para 4 el viernes a las 21:00 a nombre de Carmen, c@x.com"
    )

    assert "Resumen de tu reserva" in reply.text
    assert "¿Todo correcto?" in reply.text
    assert "Responde sí" in reply.text
    assert "dime qué dato quieres cambiar" in reply.text


@pytest.mark.asyncio
async def test_bad_contact_gets_an_explanation_not_a_silent_repeat() -> None:
    """'juanitogg@.eo.com' → el rechazo se explica, no se repite la pregunta en seco."""

    flow = _real_flow()
    await flow.handle("sess1", "mesa para 4 el viernes a las 21:00")
    await flow.handle("sess1", "de Carmen")
    reply = await flow.handle("sess1", "juanitogg@.eo.com")

    assert "no me cuadra como teléfono o email" in reply.text
    assert "¿Un teléfono o un email" in reply.text  # sigue pidiendo el dato


@pytest.mark.asyncio
async def test_three_failed_contacts_offer_a_human() -> None:
    flow = _real_flow()
    await flow.handle("sess1", "mesa para 4 el viernes a las 21:00")
    await flow.handle("sess1", "de Carmen")
    await flow.handle("sess1", "juanitogg@.eo.com")
    await flow.handle("sess1", "blah blah blah")
    reply = await flow.handle("sess1", "nada de nada")

    assert "910 000 000" in reply.text  # contacto del corpus
    assert "¿Un teléfono o un email" in reply.text


@pytest.mark.asyncio
async def test_stuck_resets_when_a_valid_answer_arrives() -> None:
    flow = _real_flow()
    await flow.handle("sess1", "mesa para 4 el viernes a las 21:00")
    await flow.handle("sess1", "de Carmen")
    reply = await flow.handle("sess1", "juanitogg@.eo.com")  # rechazo #1
    assert "no me cuadra" in reply.text

    reply = await flow.handle("sess1", "carmen@example.com")  # dato válido → reset

    assert "no me cuadra" not in reply.text
    assert "Resumen de tu reserva" in reply.text


# ------------------------------- fase 5: la agenda real manda antes del resumen


class SlotsScheduling:
    """Fake de agenda con API real: devuelve huecos concretos."""

    name = "slots-fake"

    def __init__(self, slots: list[time]) -> None:
        self._slots = slots
        self.queries: list[Any] = []

    async def availability(self, request: Any) -> Any:
        from app.core.ports.scheduling import AvailabilityResult, Slot

        self.queries.append(request)
        return AvailabilityResult(
            kind="slots",
            url="https://kalendme.example",
            slots=[Slot(start=s, duration_minutes=90, available=True) for s in self._slots],
        )

    async def booking_link(self, request: Any) -> str:
        return "https://kalendme.example/reserva"

    async def create_booking(self, request: Any) -> Any:
        from app.core.ports.scheduling import BookingConfirmation

        return BookingConfirmation(provider="kalendme", event_id="evt-1")


class FailingCreateScheduling(SlotsScheduling):
    """Agenda con API cuyo create_booking falla: debe caer al enlace."""

    async def create_booking(self, request: Any) -> Any:
        raise RuntimeError("kalendme caído")


@pytest.mark.asyncio
async def test_unavailable_time_is_rejected_with_alternatives() -> None:
    """22:00 pedida, solo hay 20:00 y 20:30: la agenda real manda."""

    scheduling = SlotsScheduling([time(20, 0), time(20, 30)])
    flow = BookingFlow(
        store=FakeStore(),
        extractor=ScriptedExtractor(
            [
                SlotUpdates(party_size=2, booking_date=date(2026, 12, 3), booking_time=time(22, 0)),
                SlotUpdates(name="Carmen"),
                SlotUpdates(contact="c@example.com"),
                SlotUpdates(booking_time=time(20, 30)),
            ]
        ),
        scheduling=scheduling,
    )
    await flow.handle("sess1", "mesa para 2 el 03/12/2026 a las 22:00")
    await flow.handle("sess1", "de Carmen")
    reply = await flow.handle("sess1", "c@example.com")

    assert "A las 22:00 del 03/12/2026 no tenemos mesa libre" in reply.text
    assert "20:00, 20:30" in reply.text
    assert reply.state == BookingState.COLLECTING

    # La hora se anuló: la sesión vuelve a preguntar hora, y la nueva pasa.
    session = flow.store.load("demo", "sess1")
    assert session.booking_time is None
    reply = await flow.handle("sess1", "a las 20:30")
    assert "Resumen de tu reserva" in reply.text
    assert "20:30" in reply.text


@pytest.mark.asyncio
async def test_available_time_keeps_the_summary() -> None:
    scheduling = SlotsScheduling([time(22, 0), time(20, 30)])
    flow = BookingFlow(
        store=FakeStore(),
        extractor=ScriptedExtractor(
            [
                SlotUpdates(party_size=2, booking_date=date(2026, 12, 3), booking_time=time(22, 0)),
                SlotUpdates(name="Carmen"),
                SlotUpdates(contact="c@example.com"),
            ]
        ),
        scheduling=scheduling,
    )
    await flow.handle("sess1", "mesa para 2 el 03/12/2026 a las 22:00")
    await flow.handle("sess1", "de Carmen")
    reply = await flow.handle("sess1", "c@example.com")

    assert "Resumen de tu reserva" in reply.text
    assert "no tenemos mesa" not in reply.text


@pytest.mark.asyncio
async def test_day_without_slots_asks_for_another_day() -> None:
    scheduling = SlotsScheduling([])
    flow = BookingFlow(
        store=FakeStore(),
        extractor=ScriptedExtractor(
            [
                SlotUpdates(party_size=2, booking_date=date(2026, 12, 3), booking_time=time(22, 0)),
                SlotUpdates(name="Carmen"),
                SlotUpdates(contact="c@example.com"),
            ]
        ),
        scheduling=scheduling,
    )
    await flow.handle("sess1", "mesa para 2 el 03/12/2026 a las 22:00")
    await flow.handle("sess1", "de Carmen")
    reply = await flow.handle("sess1", "c@example.com")

    assert "no tenemos huecos" in reply.text
    assert "¿Probamos con otro día?" in reply.text


@pytest.mark.asyncio
async def test_confirmation_creates_the_booking_without_link() -> None:
    """Con API real: 'ok' → reserva creada en el chat, sin formulario ni enlace."""

    flow = BookingFlow(
        store=FakeStore(),
        extractor=ScriptedExtractor(
            [
                SlotUpdates(party_size=2, booking_date=date(2026, 12, 9), booking_time=time(14, 0)),
                SlotUpdates(name="Peter"),
                SlotUpdates(contact="peter@gmail.com"),
                SlotUpdates(),
                SlotUpdates(),
            ]
        ),
        scheduling=SlotsScheduling([time(14, 0)]),
    )
    await flow.handle("sess1", "mesa para 2 el 09/12/2026 a las 14:00")
    await flow.handle("sess1", "de Peter")
    await flow.handle("sess1", "peter@gmail.com")
    reply = await flow.handle("sess1", "ok")

    assert reply.link is None
    assert reply.state == BookingState.LINK_SENT
    assert "Reserva creada" in reply.text
    assert "09/12/2026" in reply.text and "14:00" in reply.text
    assert "Peter" in reply.text
    assert "Te llega la confirmación a peter@gmail.com" in reply.text


@pytest.mark.asyncio
async def test_create_booking_failure_falls_back_to_link() -> None:
    """La avería del proveedor no pierde la reserva: enlace de fallback."""

    flow = BookingFlow(
        store=FakeStore(),
        extractor=ScriptedExtractor(
            [
                SlotUpdates(party_size=2, booking_date=date(2026, 12, 9), booking_time=time(14, 0)),
                SlotUpdates(name="Peter"),
                SlotUpdates(contact="peter@gmail.com"),
                SlotUpdates(),
                SlotUpdates(),
            ]
        ),
        scheduling=FailingCreateScheduling([time(14, 0)]),
    )
    await flow.handle("sess1", "mesa para 2 el 09/12/2026 a las 14:00")
    await flow.handle("sess1", "de Peter")
    await flow.handle("sess1", "peter@gmail.com")
    reply = await flow.handle("sess1", "ok")

    assert reply.link == "https://kalendme.example/reserva"
    assert "Aquí tienes el enlace" in reply.text


@pytest.mark.asyncio
async def test_offered_slots_are_filtered_by_restaurant_rules() -> None:
    """Un hueco que nuestras reglas rechazan (08:00) nunca se ofrece."""

    scheduling = SlotsScheduling([time(8, 0), time(20, 30), time(21, 0)])
    flow = BookingFlow(
        store=FakeStore(),
        extractor=ScriptedExtractor(
            [
                SlotUpdates(party_size=2, booking_date=date(2026, 12, 3), booking_time=time(22, 0)),
                SlotUpdates(name="Carmen"),
                SlotUpdates(contact="c@example.com"),
            ]
        ),
        scheduling=scheduling,
    )
    await flow.handle("sess1", "mesa para 2 el 03/12/2026 a las 22:00")
    await flow.handle("sess1", "de Carmen")
    reply = await flow.handle("sess1", "c@example.com")

    assert "08:00" not in reply.text  # fuera del horario: ni se menciona
    assert "20:30, 21:00" in reply.text
