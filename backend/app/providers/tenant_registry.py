"""Registro de tenants desde configuración (Settings), sin red.

Un tenant = un restaurante: display_name + proveedor de agenda. Se declara
en `TENANTS_JSON` (JSON por variable de entorno — en producción vendrá de
PostgreSQL, igual que el resto de la persistencia). El tenant por defecto
de `Settings` siempre existe, aunque `TENANTS_JSON` esté vacío.
"""

from __future__ import annotations

import json
from pathlib import Path

import structlog

from app.config import Settings
from app.core.errors import ConfigurationError
from app.core.ports.tenant import TenantConfig

log = structlog.get_logger(__name__)


def parse_tenants(settings: Settings) -> dict[str, TenantConfig]:
    """Tenants declarados + el por defecto. Invalid JSON es error de arranque."""

    tenants: dict[str, TenantConfig] = {}

    raw = settings.tenants_json.strip()
    if raw:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ConfigurationError(f"TENANTS_JSON no es JSON válido: {exc}") from exc
        if not isinstance(payload, list):
            raise ConfigurationError("TENANTS_JSON debe ser una lista de tenants.")
        for entry in payload:
            if not isinstance(entry, dict) or "tenant_id" not in entry:
                raise ConfigurationError("Cada tenant de TENANTS_JSON necesita al menos tenant_id.")
            tenant_id = str(entry["tenant_id"])
            corpus_root = str(entry.get("corpus_root", "corpus"))
            if not Path(corpus_root).is_dir():
                raise ConfigurationError(
                    f"corpus_root del tenant '{tenant_id}' no existe: {corpus_root}"
                )
            config = TenantConfig(
                tenant_id=tenant_id,
                display_name=str(entry.get("display_name", tenant_id)),
                scheduling_provider=str(entry.get("scheduling_provider", "calendly_link")),
                scheduling_url=str(entry.get("scheduling_url", "")),
                scheduling_extra=dict(entry.get("scheduling_extra", {})),
                corpus_root=corpus_root,
            )
            tenants[tenant_id] = config

    default = TenantConfig(
        tenant_id=settings.default_tenant,
        display_name="Demo",
        scheduling_provider=settings.scheduling_provider,
        scheduling_url=settings.kalendme_booking_url or settings.calendly_url,
    )
    tenants.setdefault(settings.default_tenant, default)
    return tenants


class SettingsTenantDirectory:
    """Implementa el Protocol TenantDirectory; resuelve de memoria."""

    def __init__(self, tenants: dict[str, TenantConfig]) -> None:
        self._tenants = dict(tenants)

    def get(self, tenant_id: str) -> TenantConfig | None:
        return self._tenants.get(tenant_id)

    def ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._tenants))
