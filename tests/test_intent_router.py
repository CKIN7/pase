"""El router de intención: clasificación LLM, fallback de keywords y encaminado."""

import pytest

from app.config import Settings
from app.core.contracts import InboundMessage
from app.core.orchestrator import Orchestrator
from app.core.routing.router import IntentRouter
from app.core.routing.schema import IntentOutput

# --------------------------------------------------------------- fallback


async def test_fallback_detects_booking_intent() -> None:
    router = IntentRouter(llm=None)

    decision = await router.classify("Quiero una mesa para 4 el viernes", "es")

    assert decision.intent == "booking"
    assert decision.via == "fallback"


async def test_fallback_booking_question_stays_question() -> None:
    router = IntentRouter(llm=None)

    # "¿se puede reservar para grupos grandes?" pide información, no mesa.
    decision = await router.classify("¿Se puede reservar para grupos grandes?", "es")

    assert decision.intent == "question"


async def test_fallback_detects_complaint() -> None:
    router = IntentRouter(llm=None)

    decision = await router.classify("Quiero hablar con el gerente, fue terrible", "es")

    assert decision.intent == "complaint"


async def test_fallback_default_is_question() -> None:
    router = IntentRouter(llm=None)

    decision = await router.classify("¿Tenéis terraza?", "es")

    assert decision.intent == "question"


# ------------------------------------------------------------------- LLM


class FakeRouterLLM:
    name = "fake-router"
    model = "fake"

    def __init__(self, output: IntentOutput) -> None:
        self._output = output
        self.calls: list[dict] = []

    async def structured(self, *, system, user, schema_model, temperature=0.0):
        self.calls.append({"system": system, "user": user})
        return self._output


async def test_llm_router_classifies_booking() -> None:
    llm = FakeRouterLLM(
        IntentOutput(intent="booking", confidence=0.95, reason="pide mesa el viernes")
    )
    router = IntentRouter(llm=llm)

    decision = await router.classify("mesa para 4 el viernes", "es")

    assert decision.intent == "booking"
    assert decision.via == "router"
    assert decision.confidence == 0.95
    assert llm.calls[0]["system"] == router._prompt


async def test_llm_failure_falls_back_instead_of_failing() -> None:
    class BrokenLLM:
        name = "broken"
        model = "x"

        async def structured(self, **kwargs):
            raise RuntimeError("API caída")

    router = IntentRouter(llm=BrokenLLM())

    decision = await router.classify("¿Tenéis terraza?", "es")

    assert decision.intent == "question"
    assert decision.via == "fallback"


# ------------------------------------------------------ encaminado en el turno


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        env="test",
        answer_provider="echo",
        answer_model="echo-test",
        log_level="WARNING",
    )


class NoRetrieval:
    pass


async def _collect(events):
    return [event async for event in events]


@pytest.mark.asyncio
async def test_complaint_produces_handoff_without_llm_answer() -> None:
    settings = _settings()
    from app.providers.echo import EchoLLM

    orch = Orchestrator(
        settings=settings,
        llm=EchoLLM("echo"),
        retrieval=None,
        router=IntentRouter(llm=None),  # fallback: keywords
    )

    events = await _collect(
        orch.stream_reply(
            InboundMessage(tenant_id="demo", text="Fue terrible, quiero hablar con el gerente")
        )
    )

    kinds = [e.type for e in events]
    assert "handoff" in kinds
    assert kinds[-1] == "done"
    handoff = next(e for e in events if e.type == "handoff")
    assert handoff.reason == "complaint"


@pytest.mark.asyncio
async def test_booking_gets_ack_and_never_reaches_the_llm_answer() -> None:
    settings = _settings()
    from app.providers.echo import EchoLLM

    class SpyLLM(EchoLLM):
        def __init__(self) -> None:
            super().__init__("echo")
            self.answered = 0

        async def structured(self, **kwargs):
            self.answered += 1
            return await super().structured(**kwargs)

    llm = SpyLLM()
    orch = Orchestrator(settings=settings, llm=llm, retrieval=None, router=IntentRouter(llm=None))

    events = await _collect(
        orch.stream_reply(
            InboundMessage(tenant_id="demo", text="Quiero reservar mesa para el sábado")
        )
    )

    kinds = [e.type for e in events]
    assert kinds[-1] == "done"
    assert "citation" not in kinds
    text = "".join(e.text for e in events if e.type == "token")
    assert "reserva" in text.lower()


# ------------------------- sesión activa manda sobre el router (bug de la web)


@pytest.mark.asyncio
async def test_active_booking_session_keeps_the_flow_without_keywords() -> None:
    """'de Testeo local' no suena a reserva pero la sesión COLLECTING manda."""

    from app.core.booking.domain import BookingState
    from app.core.booking.extractor import DeterministicExtractor
    from app.core.booking.flow import BookingFlow
    from app.core.ports.scheduling import AvailabilityResult

    class Store:
        def __init__(self) -> None:
            self.session = None

        def load(self, tenant_id, session_id):
            return self.session

        def save(self, session):
            self.session = session

    class Sched:
        name = "fake"

        async def availability(self, request):
            return AvailabilityResult(kind="link_only")

        async def booking_link(self, request):
            return "https://calendly.example"

    store = Store()
    booking = BookingFlow(store=store, extractor=DeterministicExtractor(), scheduling=Sched())
    settings = Settings(_env_file=None, env="test", answer_provider="echo", answer_model="x")
    from app.providers.echo import EchoLLM

    orch = Orchestrator(
        settings=settings,
        llm=EchoLLM("echo"),
        retrieval=None,
        router=IntentRouter(llm=None),
        booking=booking,
    )

    await _collect(
        orch.stream_reply(InboundMessage(tenant_id="demo", text="mesa para 4 el martes a las 21"))
    )
    assert store.session.state == BookingState.COLLECTING

    # "de Testeo local": sin keywords de reserva, pero la sesión manda.
    events = await _collect(
        orch.stream_reply(InboundMessage(tenant_id="demo", text="de Testeo local"))
    )
    kinds = [e.type for e in events]
    assert kinds[-1] == "done"
    text = "".join(e.text for e in events if e.type == "token")
    assert "teléfono o un email" in text, (
        f"debería pedir el contacto, no responder no-consta: {text}"
    )
    assert store.session.name == "Testeo Local"


async def test_fallback_event_words_go_to_booking_flow() -> None:
    router = IntentRouter(llm=None)

    decision = await router.classify("quiero organizar una boda para 60 invitados", "es")

    assert decision.intent == "booking"
