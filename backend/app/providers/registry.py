"""Registro de proveedores: nombre en configuración → implementación.

Añadir un proveedor es añadir una entrada aquí y su adaptador. El núcleo no cambia.
"""

from __future__ import annotations

from collections.abc import Callable

from app.config import Settings
from app.core.errors import ConfigurationError
from app.core.ports.llm import LLMProvider
from app.providers.echo import EchoLLM

LLMFactories = dict[str, Callable[[str], LLMProvider]]

LLM_PROVIDERS: LLMFactories = {
    "echo": EchoLLM,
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
