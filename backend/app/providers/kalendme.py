"""Adaptador KalendMe: disponibilidad real vía API (fase 5).

A diferencia de Calendly Free, KalendMe expone la agenda por API: el bot puede
comprobar huecos reales antes de mostrar el resumen, así que lo que confirma
el cliente existe. Fail closed en ambos sentidos:

- Si la API falla, se degrada a `link_only` — la reserva nunca se bloquea por
  una avería del proveedor, pero tampoco se afirma disponibilidad sin datos.
- Los huecos devueltos son la única fuente de "hay mesa": las reglas de
  `rules.py` filtran antes; esto filtra después, contra el calendario real.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import structlog

from app.core.ports.scheduling import AvailabilityResult, BookingRequest, Slot

log = structlog.get_logger(__name__)

_TIMEOUT_SECONDS = 10.0


class KalendmeProvider:
    """Implementa el Protocol Scheduling con la API v1 de KalendMe."""

    name = "kalendme"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        user_id: str,
        link_id: str,
        booking_url: str,
        time_zone: str = "Europe/Madrid",
        duration_minutes: int = 90,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._api_key = api_key
        self._user_id = user_id
        self._link_id = link_id
        self._booking_url = booking_url
        self._time_zone = time_zone
        self._duration = duration_minutes
        # Factory de cliente: el sustituto en pruebas inyecta un MockTransport.
        self._client_factory: Callable[[], httpx.AsyncClient] = lambda: httpx.AsyncClient(
            timeout=_TIMEOUT_SECONDS
        )

    async def availability(self, request: BookingRequest) -> AvailabilityResult:
        if request.booking_date is None:
            # Sin fecha no hay ventana que consultar: link_only (comportamiento
            # de Calendly). El flujo solo pregunta huecos con fecha concreta.
            return AvailabilityResult(kind="link_only", url=self._booking_url)
        try:
            slots = await self._fetch_day_slots(request.booking_date)
        except Exception as exc:  # noqa: BLE001 - fail closed a link_only
            log.warning("kalendme.availability_error", error=str(exc))
            return AvailabilityResult(
                kind="link_only",
                url=self._booking_url,
                note="La disponibilidad se confirma en el calendario del restaurante.",
            )
        return AvailabilityResult(
            kind="slots",
            url=self._booking_url,
            slots=slots,
            note=f"Huecos reales del {request.booking_date.isoformat()}",
        )

    async def booking_link(self, request: BookingRequest) -> str:
        # Fase 5 PR1: el enlace público sigue siendo la vía de cierre. El PR2
        # creará la reserva por API (POST calendar-events) tras el "sí".
        return self._booking_url

    async def _fetch_day_slots(self, day: date) -> list[Slot]:
        """Huecos del link para un día, en la zona horaria del restaurante."""

        tz = ZoneInfo(self._time_zone)
        day_start = datetime.combine(day, time(0, 0), tzinfo=tz)
        day_end = day_start + timedelta(days=1)
        params: dict[str, str | int] = {
            "startTimestamp": int(day_start.timestamp() * 1000),
            "endTimestamp": int(day_end.timestamp() * 1000),
            "durationMinutes": self._duration,
            "timeZone": self._time_zone,
        }
        url = f"{self._base}/api/v1/users/{self._user_id}/links/{self._link_id}/availability"
        client = self._client_factory()
        async with client:
            response = await client.get(
                url,
                params=params,
                headers={"Authorization": f"Bearer {self._api_key}"},
            )
            response.raise_for_status()
            data = response.json()

        slots: list[Slot] = []
        for epoch_ms in data.get("availableDateTimes", []):
            local = datetime.fromtimestamp(epoch_ms / 1000, tz=tz)
            slots.append(
                Slot(
                    start=local.time().replace(second=0, microsecond=0),
                    duration_minutes=self._duration,
                    available=True,
                )
            )
        log.info(
            "kalendme.slots",
            date=day.isoformat(),
            count=len(slots),
            time_zone=self._time_zone,
        )
        return slots
