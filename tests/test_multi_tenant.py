"""Multi-tenant (fase 6 PR 0, deuda de fase 5).

Aislamiento entre dos restaurantes: cada tenant su agenda, sus sesiones y
sus reservas. También el fallback: proveedor mal configurado degrada a
link-only, nunca bloquea la reserva.
"""

from __future__ import annotations

import json
from datetime import date

import pytest

from app.config import Settings
from app.core.booking.extractor import DeterministicExtractor
from app.core.booking.flow import BookingFlow
from app.core.errors import ConfigurationError
from app.core.ports.scheduling import (
    AvailabilityResult,
    BookingConfirmation,
    BookingRequest,
)
from app.core.ports.tenant import TenantConfig
from app.providers.registry import build_scheduling_for_tenant
from app.providers.sqlite_booking_store import SQLiteBookingStore
from app.providers.tenant_registry import SettingsTenantDirectory, parse_tenants


def _settings(tenants: str = "", default_tenant: str = "demo") -> Settings:
    return Settings(
        _env_file=None,
        default_tenant=default_tenant,
        tenants_json=tenants,
        scheduling_provider="calendly_link",
        calendly_url="https://calendly.com/demo/reserva",
    )


def _tenant(tenant_id: str, **kw: str | dict[str, str]) -> TenantConfig:
    extra = kw.pop("scheduling_extra", {})  # type: ignore[assignment]
    return TenantConfig(
        tenant_id=tenant_id,
        display_name=kw.pop("display_name", tenant_id),
        scheduling_provider=kw.pop("scheduling_provider", "calendly_link"),
        scheduling_url=kw.pop("scheduling_url", ""),
        scheduling_extra=dict(extra),  # type: ignore[arg-type]
    )


class _FakeScheduling:
    name = "fake"

    def __init__(self, tenant: str) -> None:
        self.tenant = tenant

    async def availability(self, request: BookingRequest) -> AvailabilityResult:
        return AvailabilityResult(kind="link_only", url=f"https://fake/{self.tenant}")

    async def booking_link(self, request: BookingRequest) -> str:
        return f"https://fake/{self.tenant}"

    async def create_booking(self, request: BookingRequest) -> BookingConfirmation | None:
        return None


class TestDirectory:
    def test_default_tenant_existe_sin_tenants_json(self) -> None:
        directory = SettingsTenantDirectory(parse_tenants(_settings()))
        assert directory.ids() == ("demo",)
        demo = directory.get("demo")
        assert demo is not None
        assert demo.scheduling_provider == "calendly_link"

    def test_tenants_json_declara_varios(self) -> None:
        raw = json.dumps(
            [
                {"tenant_id": "cazuela", "display_name": "La Cazuela"},
                {
                    "tenant_id": "zen",
                    "scheduling_provider": "kalendme",
                    "scheduling_url": "https://kalendme.com/zen/30",
                },
            ]
        )
        directory = SettingsTenantDirectory(parse_tenants(_settings(tenants=raw)))
        assert directory.ids() == ("cazuela", "demo", "zen")
        cazuela = directory.get("cazuela")
        assert cazuela is not None
        assert cazuela.display_name == "La Cazuela"

    def test_tenants_json_invalido_falla_en_arranque(self) -> None:
        with pytest.raises(ConfigurationError):
            parse_tenants(_settings(tenants="no-es-json"))

    def test_tenants_json_no_lista_falla(self) -> None:
        with pytest.raises(ConfigurationError):
            parse_tenants(_settings(tenants='{"tenant_id": "x"}'))

    def test_entrada_sin_tenant_id_falla(self) -> None:
        with pytest.raises(ConfigurationError):
            parse_tenants(_settings(tenants='[{"display_name": "x"}]'))


class TestSchedulingPorTenant:
    def test_kalendme_tenant_recibe_sus_ids_del_extra(self) -> None:
        config = _tenant(
            "zen",
            scheduling_provider="kalendme",
            scheduling_url="https://kalendme.com/zen/30",
            scheduling_extra={"KALENDME_USER_ID": "u1", "KALENDME_LINK_ID": "l1"},
        )
        settings = Settings(
            _env_file=None,
            scheduling_provider="kalendme",
            kalendme_api_key="key-global",
            kalendme_base_url="https://api.kalendme.com",
        )
        provider = build_scheduling_for_tenant(settings, config)
        assert type(provider).__name__ == "KalendmeProvider"
        assert provider._user_id == "u1"
        assert provider._link_id == "l1"
        assert provider._booking_url == "https://kalendme.com/zen/30"

    def test_kalendme_sin_config_degrada_a_link_only(self) -> None:
        config = _tenant("zen", scheduling_provider="kalendme")
        settings = _settings()  # sin KALENDME_API_KEY global
        provider = build_scheduling_for_tenant(settings, config)
        assert type(provider).__name__ == "CalendlyLinkProvider"

    def test_proveedor_desconocido_es_error_arranque(self) -> None:
        config = _tenant("x", scheduling_provider="opentable")
        with pytest.raises(ConfigurationError):
            build_scheduling_for_tenant(_settings(), config)


class TestAislamientoReservas:
    def test_sesiones_del_mismo_id_no_se_pisan_entre_tenants(self, tmp_path: object) -> None:
        store = SQLiteBookingStore(str(tmp_path) + "/bookings.db")  # type: ignore[operator]

        def flow_for(tenant: str) -> BookingFlow:
            return BookingFlow(
                store=store,
                extractor=DeterministicExtractor(),
                scheduling=_FakeScheduling(tenant),
            )

        import asyncio

        async def scenario() -> dict[str, str | None]:
            flow_demo = flow_for("demo")
            flow_zen = flow_for("zen")

            await flow_demo.handle("s1", "mesa para 2 el viernes 20:00")
            reply_zen = await flow_zen.handle("s1", "hola")

            state_demo = store.load("demo", "s1")
            state_zen = store.load("zen", "s1")
            return {
                "demo_state": state_demo.state.value if state_demo else None,
                "zen_state": state_zen.state.value if state_zen else None,
                "zen_reply_starts": reply_zen.text[:12],
            }

        result = asyncio.run(scenario())
        assert result["demo_state"] == "collecting"
        # El mismo session_id en otro tenant es su propia sesión: vacía.
        assert result["zen_state"] is None
        assert result["zen_reply_starts"] != ""

    def test_orquestador_factoria_aisla_tenant(self) -> None:
        from app.core.contracts import InboundMessage
        from app.core.orchestrator import Orchestrator

        store = SQLiteBookingStore(":memory:")
        flows = {
            t: BookingFlow(
                store=store,
                extractor=DeterministicExtractor(),
                scheduling=_FakeScheduling(t),
                tenant_id=t,
            )
            for t in ("demo", "zen")
        }

        orch = Orchestrator(
            settings=_settings(),
            llm=_FakeLLM(),
            booking_factory=lambda tenant_id: flows.get(tenant_id),
        )
        inbound = InboundMessage(tenant_id="zen", channel="web", text="mesa para 2", locale="es")
        import asyncio

        reply = asyncio.run(orch._booking_for("zen").handle("s9", "mesa para 2"))  # type: ignore[union-attr]
        assert flows["zen"].active_state("s9") is not None
        assert flows["demo"].active_state("s9") is None
        _ = reply, inbound, orch


class _FakeLLM:
    """No se usa en el TestCase del factory (no entra por stream_reply)."""

    name = "fake"
    model = "fake"

    async def complete(self, prompt: str, system: str = "") -> str:  # pragma: no cover
        return ""

    def stream(self, prompt: str, system: str = "") -> object:  # pragma: no cover
        raise NotImplementedError


class TestContratoReservaEntreTenants:
    def test_fecha_y_slot_se_guardan_por_tenant(self) -> None:
        store = SQLiteBookingStore(":memory:")
        from app.core.booking.domain import BookingSession
        from app.core.booking.machine import BookingState

        demo = BookingSession(
            tenant_id="demo", session_id="s2", state=BookingState.COLLECTING, party_size=2
        )
        zen = BookingSession(
            tenant_id="zen",
            session_id="s2",
            state=BookingState.COLLECTING,
            party_size=4,
            booking_date=date(2027, 1, 9),
        )
        store.save(demo)
        store.save(zen)

        loaded_demo = store.load("demo", "s2")
        loaded_zen = store.load("zen", "s2")
        assert loaded_demo is not None and loaded_demo.party_size == 2
        assert loaded_zen is not None and loaded_zen.party_size == 4
        assert loaded_zen.booking_date == date(2027, 1, 9)
