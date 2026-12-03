"""Configuración del servicio.

Toda la configuración entra por aquí y se valida al arrancar. Ningún módulo de
`core/` lee variables de entorno: recibe un `Settings` ya construido.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

Env = Literal["dev", "test", "prod"]
FixturesMode = Literal["off", "record", "replay"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    env: Env = "dev"
    log_level: str = "INFO"
    default_tenant: str = Field(default="demo", min_length=1)
    # Multi-tenant: declaracion JSON de los demás restaurantes (fase 6 PR 0).
    tenants_json: str = ""

    # Si apunta a una carpeta con static/web y static/widget, la API sirve
    # el front y el widget (imagen Docker de fase 6). Vacío ⇒ sin estáticos.
    static_dir: str = ""
    # Panel de trazas (PR 3). Desactivar con ENABLE_TRACES=false.
    enable_traces: bool = True
    # Admin de corpus (PR 4). Sin ADMIN_TOKEN el /api/admin queda
    # deshabilitado (fail closed): no hay atajos sin autenticar.
    admin_token: SecretStr | None = None
    # Rate limit por IP sobre /api/chat y /api/search (0 = sin límite).
    rate_limit_per_minute: int = Field(default=60, ge=0)
    # RGPD: cuántos días viven las trazas de conversación. El sink purga
    # lo vencido al arrancar y en cada despliegue (cron del VPS llega con PR 6).
    trace_retention_days: int = Field(default=30, ge=1)

    database_url: str = "sqlite:///./data/app.db"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection_prefix: str = "chunks"

    # Roles independientes: se puede clasificar con un modelo y responder con otro.
    answer_provider: str = "echo"
    answer_model: str = "gemini-3.8-flash"
    router_provider: str = "echo"
    router_model: str = "gemini-3.8-flash-lite"
    embeddings_provider: str = "gemini"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = Field(default=768, gt=0)
    scheduling_provider: str = "calendly_link"

    gemini_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None

    calendly_url: str = "https://calendly.com/tu-restaurante/reserva"

    # Fase 5: agenda con API real. SCHEDULING_PROVIDER=kalendme exige API key,
    # ids del usuario y del link, y la URL pública del link (fallback link-only).
    kalendme_api_key: SecretStr | None = None
    kalendme_user_id: str = ""
    kalendme_link_id: str = ""
    kalendme_base_url: str = "https://www.kalendme.com"
    kalendme_booking_url: str = ""
    kalendme_time_zone: str = "Europe/Madrid"
    kalendme_duration_minutes: int = Field(default=90, ge=15, le=240)

    booking_max_party_size: int = Field(default=8, ge=1, le=50)

    cors_origins: str = "http://localhost:5173"
    eval_fixtures: FixturesMode = "off"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_prod(self) -> bool:
        return self.env == "prod"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
