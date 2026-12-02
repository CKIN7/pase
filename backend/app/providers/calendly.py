"""Adaptador Calendly link-only (ADR 0003).

El plan Free no da API: `availability()` siempre es `link_only` y el enlace
lleva los datos precargados. El bot nunca consulta ni afirma disponibilidad.
"""

from __future__ import annotations

from urllib.parse import urlencode

import structlog

from app.core.ports.scheduling import (
    AvailabilityResult,
    BookingConfirmation,
    BookingRequest,
)

log = structlog.get_logger(__name__)


class CalendlyLinkProvider:
    name = "calendly"

    def __init__(self, base_url: str) -> None:
        self._base_url = base_url.rstrip("/")

    async def availability(self, request: BookingRequest) -> AvailabilityResult:
        # Sin API no hay huecos que consultar: link_only es la única verdad.
        return AvailabilityResult(
            kind="link_only",
            url=self.booking_link_sync(request),
            note="La disponibilidad se confirma en el calendario del restaurante.",
        )

    async def booking_link(self, request: BookingRequest) -> str:
        return self.booking_link_sync(request)

    async def create_booking(self, request: BookingRequest) -> BookingConfirmation | None:
        # El plan Free no tiene API: link-only es el único camino (ADR 0003).
        return None

    def booking_link_sync(self, request: BookingRequest) -> str:
        params: dict[str, str] = {}
        if request.booking_date:
            params["date"] = request.booking_date.isoformat()
            params["month"] = request.booking_date.strftime("%Y-%m")
        if request.booking_time:
            params["time"] = request.booking_time.strftime("%H:%M")
        if request.name:
            params["name"] = request.name
        if request.email:
            params["email"] = request.email
        if request.phone:
            params["phone"] = request.phone
        # a1: respuesta predefinida del event type — tamaño del grupo.
        if request.party_size:
            params["a1"] = str(request.party_size)
        link = f"{self._base_url}?{urlencode(params)}"
        log.debug("calendly.link_built", tenant_id=request.tenant_id, party_size=request.party_size)
        return link
