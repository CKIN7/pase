"""KalendmeProvider: mapeo de la API v1 y fail closed a link_only."""

from datetime import date
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.core.ports.scheduling import BookingRequest
from app.providers.kalendme import KalendmeProvider

MADRID = ZoneInfo("Europe/Madrid")


def _provider(transport: httpx.BaseTransport) -> KalendmeProvider:
    client = httpx.AsyncClient(transport=transport)
    provider = KalendmeProvider(
        base_url="https://www.kalendme.com",
        api_key="test-key",
        user_id="u1",
        link_id="l1",
        booking_url="https://www.kalendme.com/es/demo/reserva",
    )
    # Se inyecta el cliente con transport de prueba para no salir a la red.
    provider._client_factory = lambda: client  # type: ignore[attr-defined]
    return provider


def _request(day: date | None = None) -> BookingRequest:
    return BookingRequest(
        tenant_id="demo",
        party_size=2,
        booking_date=day,
        booking_time=None,
    )


def _mock(response_json: dict[str, object] | int) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(response_json, int):
            return httpx.Response(response_json, json={})
        return httpx.Response(200, json=response_json)

    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_availability_maps_epoch_ms_to_restaurant_time() -> None:
    # 10:00 y 20:30 de Madrid del 2026-12-03, en epoch ms.
    from datetime import datetime

    t1 = int(datetime(2026, 12, 3, 10, 0, tzinfo=MADRID).timestamp() * 1000)
    t2 = int(datetime(2026, 12, 3, 20, 30, tzinfo=MADRID).timestamp() * 1000)
    provider = _provider(_mock({"availableDateTimes": [t1, t2]}))

    result = await provider.availability(_request(date(2026, 12, 3)))

    assert result.kind == "slots"
    starts = [s.start for s in result.slots]
    assert starts == [
        datetime(2026, 12, 3, 10, 0, tzinfo=MADRID).time(),
        datetime(2026, 12, 3, 20, 30, tzinfo=MADRID).time(),
    ]
    assert all(s.available for s in result.slots)


@pytest.mark.asyncio
async def test_api_error_falls_back_to_link_only() -> None:
    provider = _provider(_mock(500))

    result = await provider.availability(_request(date(2026, 12, 3)))

    # Fail closed: sin datos no se afirma disponibilidad, pero la reserva
    # no se bloquea — se degrada al camino link_only.
    assert result.kind == "link_only"
    assert result.url == "https://www.kalendme.com/es/demo/reserva"


@pytest.mark.asyncio
async def test_no_date_means_link_only() -> None:
    provider = _provider(_mock({"availableDateTimes": []}))

    result = await provider.availability(_request(None))

    assert result.kind == "link_only"


@pytest.mark.asyncio
async def test_day_with_no_slots_is_slots_empty() -> None:
    provider = _provider(_mock({"availableDateTimes": []}))

    result = await provider.availability(_request(date(2026, 12, 3)))

    assert result.kind == "slots"
    assert result.slots == []


@pytest.mark.asyncio
async def test_booking_link_is_the_public_url() -> None:
    provider = _provider(_mock({"availableDateTimes": []}))

    link = await provider.booking_link(_request(date(2026, 12, 3)))

    assert link == "https://www.kalendme.com/es/demo/reserva"
