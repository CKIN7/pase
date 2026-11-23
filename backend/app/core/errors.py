"""Errores del dominio y de configuración.

Los routers no construyen respuestas de error: el handler central traduce estos tipos.
"""

from __future__ import annotations


class AppError(Exception):
    """Error de negocio con código estable y status HTTP explícito."""

    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class ConfigurationError(AppError):
    """Configuración inválida. Debe fallar al arrancar, no en la primera petición."""

    def __init__(self, message: str) -> None:
        super().__init__(code="configuration_error", message=message, status=500)


class ProviderError(AppError):
    """Fallo de un proveedor externo (LLM, embeddings, vector store)."""

    def __init__(self, message: str, *, code: str = "provider_error") -> None:
        super().__init__(code=code, message=message, status=503)
