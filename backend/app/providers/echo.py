"""Proveedor de eco: hace viable la fase 0 sin coste ni claves.

No es un mock de test: es un adaptador real que cumple el puerto de LLM y permite
validar streaming, contrato de eventos y front antes de conectar Gemini.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from typing import Any

from app.core.ports.llm import Capabilities, Message


class EchoLLM:
    name = "echo"

    def __init__(self, model: str) -> None:
        self.model = model
        self.capabilities = Capabilities(
            streaming=True,
            structured_output=True,
            tools=False,
            max_context_tokens=8192,
        )

    def _compose(self, messages: Sequence[Message]) -> str:
        question = messages[-1].content if messages else ""
        return (
            "Estoy en pruebas y todavía no puedo consultar el menú, los horarios ni la "
            f"disponibilidad del restaurante. En cuanto tenga el corpus cargado respondo "
            f"tu pregunta con la fuente exacta. Has dicho: «{question}»."
        )

    async def stream(
        self,
        messages: Sequence[Message],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        del temperature, max_tokens
        for word in self._compose(messages).split(" "):
            yield word + " "
            await asyncio.sleep(0)

    async def structured(
        self,
        *,
        prompt: str,
        schema: dict[str, Any],
        context: str,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        del prompt, schema, temperature
        return {
            "answer": context or "No consta en la información disponible.",
            "citations": [],
            "insufficient_context": not bool(context),
            "confidence": 0.0,
        }
