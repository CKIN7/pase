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
from app.core.ports.vector_store import VectorStore
from app.providers.echo import EchoLLM
from app.providers.embedding_cache import CachedEmbeddings
from app.providers.gemini.embed import GeminiEmbeddings
from app.providers.gemini.llm import GeminiLLM
from app.providers.qdrant_store import QdrantStore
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
    settings: Settings, cache: SQLiteChunkStore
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
