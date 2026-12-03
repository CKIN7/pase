"""Puerto del directorio de tenants (multi-tenant, fase 5/6).

`tenant_id` lo resuelve el servidor, nunca el cliente (contrato v0.1). Este
puerto define *qué significa* cada tenant: su nombre visible y con qué
proveedor de agenda reserva. El corpus compartido vive en `default_tenant`
hasta que el admin de corpus (PR4) traiga corpus por tenant.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class TenantConfig:
    tenant_id: str
    display_name: str
    # 'calendly_link' (sin API) o 'kalendme' (API real).
    scheduling_provider: str
    # URL pública del link: Calendly precargado o la página pública del link
    # de KalendMe (fallback link-only).
    scheduling_url: str = ""
    # Valores específicos del proveedor por tenant (p. ej. KALENDME_USER_ID).
    scheduling_extra: dict[str, str] = field(default_factory=dict)
    # Raíz del corpus del tenant (fase 6 PR 4). Cada restaurante edita SU
    # contenido; el tenant por defecto conserva el corpus compartido original.
    corpus_root: str = "corpus"


class TenantDirectory(Protocol):
    def get(self, tenant_id: str) -> TenantConfig | None: ...

    def ids(self) -> tuple[str, ...]: ...
