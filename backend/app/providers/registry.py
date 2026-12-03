"""Registros de proveedores: nombre en configuración → implementación.

Añadir un proveedor es añadir una entrada aquí y su adaptador. El núcleo no cambia.
El arranque valida capacidades y falla rápido si el proveedor elegido no cubre el rol.
"""

from __future__ import annotations

from collections.abc import Callable

import structlog

from app.config import Settings, get_settings
from app.core.errors import ConfigurationError, ProviderError
from app.core.ports.embedding import EmbeddingProvider
from app.core.ports.llm import REQUIRED_FOR_ROUTER, LLMProvider
from app.core.ports.scheduling import SchedulingProvider
from app.core.ports.tenant import TenantConfig
from app.core.ports.vector_store import VectorStore
from app.providers.calendly import CalendlyLinkProvider
from app.providers.echo import EchoLLM
from app.providers.embedding_cache import CachedEmbeddings
from app.providers.gemini.embed import GeminiEmbeddings
from app.providers.gemini.llm import GeminiLLM
from app.providers.kalendme import KalendmeProvider
from app.providers.qdrant_store import QdrantStore
from app.providers.relational_store import RelationalChunkStore
from app.providers.sqlite_store import SQLiteChunkStore

log = structlog.get_logger(__name__)

LLMFactories = dict[str, Callable[[str], LLMProvider]]


def _gemini_key() -> str:
    key = get_settings().gemini_api_key
    return key.get_secret_value() if key else ""


LLM_PROVIDERS: LLMFactories = {
    "echo": EchoLLM,
    "gemini": lambda model: GeminiLLM(
        api_key=_gemini_key(),
        model=model,
    ),
}

EMBEDDING_PROVIDERS: dict[str, Callable[[Settings], EmbeddingProvider]] = {
    "gemini": lambda settings: GeminiEmbeddings(
        api_key=settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else "",
        model=settings.embedding_model,
        dim=settings.embedding_dim,
    ),
}


def build_llm(
    settings: Settings,
    *,
    role: str,
    provider_name: str,
    model: str,
    required: frozenset[str],
) -> LLMProvider:
    factory = LLM_PROVIDERS.get(provider_name)
    if factory is None:
        known = ", ".join(sorted(LLM_PROVIDERS))
        raise ConfigurationError(
            f"proveedor de LLM desconocido para el rol '{role}': "
            f"'{provider_name}'. Disponibles: {known}."
        )

    provider = factory(model)
    missing = required - provider.capabilities.supported()
    if missing:
        raise ConfigurationError(
            f"el proveedor '{provider_name}' no soporta {sorted(missing)}, "
            f"requerido por el rol '{role}'."
        )

    if settings.is_prod and provider_name == "echo":
        raise ConfigurationError("el proveedor 'echo' no puede usarse en producción.")

    return provider


def build_router_llm(settings: Settings) -> LLMProvider | None:
    """LLM para el router de intención; None → el router usa su fallback por keywords.

    El proveedor 'echo' no sirve como router (no clasifica de verdad), y un
    proveedor desconocido no debe tumbar el arranque: se degrada al fallback.
    """

    provider_name = settings.router_provider
    if provider_name == "echo" or provider_name not in LLM_PROVIDERS:
        return None
    provider = build_llm(
        settings,
        role="router",
        provider_name=provider_name,
        model=settings.router_model,
        required=REQUIRED_FOR_ROUTER,
    )
    if settings.is_prod and settings.router_provider == "echo":
        raise ConfigurationError("el proveedor 'echo' no puede usarse en producción.")
    return provider


def build_embeddings(settings: Settings) -> EmbeddingProvider:
    factory = EMBEDDING_PROVIDERS.get(settings.embeddings_provider)
    if factory is None:
        raise ConfigurationError(
            f"proveedor de embeddings desconocido: '{settings.embeddings_provider}'. "
            f"Disponibles: {', '.join(sorted(EMBEDDING_PROVIDERS))}."
        )
    try:
        inner = factory(settings)
    except ProviderError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ConfigurationError(f"no se pudo construir embeddings: {exc}") from exc
    return inner


def build_cached_embeddings(
    settings: Settings, cache: RelationalChunkStore | SQLiteChunkStore
) -> EmbeddingProvider | None:
    """Embeddings con caché; None si el proveedor no está configurado (modo eco)."""

    if settings.embeddings_provider not in EMBEDDING_PROVIDERS:
        log.warning("registry.embeddings_disabled", provider=settings.embeddings_provider)
        return None
    if settings.is_prod and not settings.gemini_api_key:
        raise ConfigurationError("falta GEMINI_API_KEY para embeddings en producción")
    try:
        inner = build_embeddings(settings)
    except ProviderError as exc:
        if exc.code == "missing_api_key":
            log.warning("registry.embeddings_without_key")
            return None
        raise
    return CachedEmbeddings(inner, cache)


def build_vector_store(settings: Settings) -> VectorStore:
    model_slug = settings.embedding_model
    return QdrantStore(
        url=settings.qdrant_url,
        prefix=settings.qdrant_collection_prefix,
        model_slug=model_slug,
        dim=settings.embedding_dim,
    )


def build_scheduling_for_tenant(settings: Settings, config: TenantConfig) -> SchedulingProvider:
    """Agenda de un tenant concreto, con fallback link-only garantizado.

    Nunca devuelve None: si al tenant le falta configuración del proveedor
    elegido, se degrada a link-only con warning — la reserva no se bloquea
    por un error de configuración parcial (mismo espíritu que el fail closed
    del provider ante avería de la API).
    """

    if config.scheduling_provider == "kalendme":
        user_id = config.scheduling_extra.get("KALENDME_USER_ID", settings.kalendme_user_id)
        link_id = config.scheduling_extra.get("KALENDME_LINK_ID", settings.kalendme_link_id)
        booking_url = config.scheduling_url or settings.kalendme_booking_url
        if settings.kalendme_api_key and user_id and link_id and booking_url:
            return KalendmeProvider(
                base_url=settings.kalendme_base_url,
                api_key=settings.kalendme_api_key.get_secret_value(),
                user_id=user_id,
                link_id=link_id,
                booking_url=booking_url,
                time_zone=config.scheduling_extra.get(
                    "KALENDME_TIME_ZONE", settings.kalendme_time_zone
                ),
                duration_minutes=settings.kalendme_duration_minutes,
            )
        log.warning(
            "registry.tenant_scheduling_degraded",
            tenant_id=config.tenant_id,
            reason="configuración de kalendme incompleta — link-only",
        )
        return CalendlyLinkProvider(base_url=booking_url or settings.calendly_url)

    if config.scheduling_provider != "calendly_link":
        raise ConfigurationError(
            "SCHEDULING_PROVIDER desconocido para el tenant "
            f"'{config.tenant_id}': '{config.scheduling_provider}'."
        )
    return CalendlyLinkProvider(base_url=config.scheduling_url or settings.calendly_url)


def build_scheduling(settings: Settings) -> SchedulingProvider:
    """Agenda según SCHEDULING_PROVIDER: kalendme (API real) o calendly (link-only).

    'kalendme' sin su configuración completa es un error de arranque: mejor
    tumbar el despliegue que degradar el producto en silencio.
    """

    if settings.scheduling_provider == "kalendme":
        api_key = settings.kalendme_api_key
        missing = [
            name
            for name, value in (
                ("KALENDME_API_KEY", api_key),
                ("KALENDME_USER_ID", settings.kalendme_user_id),
                ("KALENDME_LINK_ID", settings.kalendme_link_id),
                ("KALENDME_BOOKING_URL", settings.kalendme_booking_url),
            )
            if value is None or value == ""
        ]
        if missing or api_key is None:
            raise ConfigurationError(
                f"SCHEDULING_PROVIDER=kalendme sin configurar: faltan {', '.join(missing)}."
            )
        return KalendmeProvider(
            base_url=settings.kalendme_base_url,
            api_key=api_key.get_secret_value(),
            user_id=settings.kalendme_user_id,
            link_id=settings.kalendme_link_id,
            booking_url=settings.kalendme_booking_url,
            time_zone=settings.kalendme_time_zone,
            duration_minutes=settings.kalendme_duration_minutes,
        )
    if settings.scheduling_provider != "calendly_link":
        raise ConfigurationError(
            f"SCHEDULING_PROVIDER desconocido: '{settings.scheduling_provider}'. "
            "Disponibles: calendly_link, kalendme."
        )
    return CalendlyLinkProvider(base_url=settings.calendly_url)
