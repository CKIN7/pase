"""Puerto de LLM.

Un adaptador declara sus capacidades; el arranque falla si no cubre lo que el rol
necesita. Así un proveedor sin salida estructurada no degrada en silencio.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.core.contracts import Role

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class Message:
    role: Role
    content: str


@dataclass(frozen=True)
class Capabilities:
    streaming: bool
    structured_output: bool
    tools: bool
    max_context_tokens: int

    def supported(self) -> frozenset[str]:
        names = set()
        if self.streaming:
            names.add("streaming")
        if self.structured_output:
            names.add("structured_output")
        if self.tools:
            names.add("tools")
        return frozenset(names)


# Lo que un modelo de respuesta necesita para servir al producto.
REQUIRED_FOR_ANSWER = frozenset({"streaming", "structured_output"})
# El router solo necesita salida estructurada.
REQUIRED_FOR_ROUTER = frozenset({"structured_output"})


class LLMProvider(Protocol):
    name: str
    model: str
    capabilities: Capabilities

    def stream(
        self,
        messages: Sequence[Message],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]: ...

    async def structured(
        self,
        *,
        system: str,
        user: str,
        schema_model: type[T],
        temperature: float = 0.0,
    ) -> T: ...
