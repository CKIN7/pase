"""Contrato contra la API real de KalendMe (fase 5).

Se salta sin KALENDME_API_KEY: como los demás tests de contrato, corre en local
con credenciales y no en CI.
"""

from __future__ import annotations

import os
from datetime import date, timedelta

import pytest

from app.core.ports.scheduling import BookingRequest
from app.providers.kalendme import KalendmeProvider

pytestmark = pytest.mark.skipif(
    not os.environ.get("KALENDME_API_KEY"),
    reason="KALENDME_API_KEY no definida",
)


def _provider() -> KalendmeProvider:
    return KalendmeProvider(
        base_url=os.environ.get("KALENDME_BASE_URL", "https://www.kalendme.com"),
        api_key=os.environ["KALENDME_API_KEY"],
        user_id=os.environ.get("KALENDME_USER_ID", ""),
        link_id=os.environ.get("KALENDME_LINK_ID", ""),
        booking_url=os.environ.get("KALENDME_BOOKING_URL", ""),
        time_zone=os.environ.get("KALENDME_TIME_ZONE", "Europe/Madrid"),
        duration_minutes=int(os.environ.get("KALENDME_DURATION_MINUTES", "90")),
    )


@pytest.mark.asyncio
async def test_availability_returns_slots_for_tomorrow() -> None:
    provider = _provider()
    tomorrow = date.today() + timedelta(days=1)

    result = await provider.availability(
        BookingRequest(
            tenant_id="contract",
            party_size=2,
            booking_date=tomorrow,
            booking_time=None,
        )
    )

    # La llamada no debe fallar; puede haber huecos o no (domingos, etc.),
    # pero el contrato es: kind 'slots' o 'link_only' — nunca excepción.
    assert result.kind in {"slots", "link_only"}
    if result.kind == "slots":
        print(f"\nhuecos {tomorrow}: {[s.start.strftime('%H:%M') for s in result.slots]}")
