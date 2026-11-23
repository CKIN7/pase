from collections.abc import AsyncIterator, Sequence
from typing import Any

import pytest

from app.bootstrap import build_deps
from app.config import Settings
from app.core.errors import ConfigurationError
from app.core.ports.llm import Capabilities, Message
from app.providers import registry


class NoStructuredOutputLLM:
    """Proveedor que cumple el Protocol pero no la capacidad requerida."""

    name = "no-structured"
    model = "x"
    capabilities = Capabilities(
        streaming=True,
        structured_output=False,
        tools=False,
        max_context_tokens=4096,
    )

    def __init__(self, model: str) -> None:
        self.model = model

    def stream(self, messages: Sequence[Message], **_: Any) -> AsyncIterator[str]:
        raise NotImplementedError

    async def structured(self, **_: Any) -> dict[str, Any]:
        raise NotImplementedError


def _settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "_env_file": None,
        "env": "test",
        "answer_provider": "echo",
        "answer_model": "echo-test",
    }
    base.update(overrides)
    return Settings(**base)


def test_unknown_provider_fails_at_startup() -> None:
    with pytest.raises(ConfigurationError, match="desconocido"):
        build_deps(_settings(answer_provider="inexistente"))


def test_provider_without_required_capability_fails_at_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(registry.LLM_PROVIDERS, "no-structured", NoStructuredOutputLLM)

    with pytest.raises(ConfigurationError, match="no soporta"):
        build_deps(_settings(answer_provider="no-structured"))


def test_echo_provider_is_forbidden_in_production() -> None:
    with pytest.raises(ConfigurationError, match="producción"):
        build_deps(_settings(env="prod", answer_provider="echo"))


def test_cors_origins_are_parsed() -> None:
    settings = _settings(cors_origins="http://a.test, http://b.test ,")

    assert settings.cors_origin_list == ["http://a.test", "http://b.test"]


def test_settings_ignore_unknown_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALGUNA_VARIABLE_AJENA", "x")

    assert _settings().default_tenant == "demo"
