"""Proveedor de eco: hace viable la fase 0 sin coste ni claves.

No es un mock de test: es un adaptador real que cumple el puerto de LLM y permite
validar streaming, contrato de eventos y front antes de conectar Gemini.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from typing import TypeVar, cast

from pydantic import BaseModel

from app.core.ports.llm import Capabilities, Message
from app.core.rag.answer_schema import AnswerOutput, Citation

T = TypeVar("T", bound=BaseModel)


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
        system: str,
        user: str,
        schema_model: type[T],
        temperature: float = 0.0,
    ) -> T:
        """Respuesta determinista a partir del contexto: primera cita del contexto.

        Permite demostrar el pipeline completo (retrieval → schema → validación →
        eventos) sin claves ni coste. No es un mock de test: es el adaptador de fase 0.
        """

        del system, temperature
        block = next((line for line in user.splitlines() if line.startswith("[c_")), "")
        chunk_id = block.split("|")[0].strip("[] ") if block else ""
        text_start = user.find("\n", user.find(block)) + 1 if block else 0
        text_end = user.find("\n\n---", text_start)
        answer = user[text_start : text_end if text_end != -1 else None].strip()

        if not chunk_id or not answer:
            return cast(
                T,
                AnswerOutput(
                    answer="No lo tengo en la información del restaurante todavía.",
                    citations=[],
                    insufficient_context=True,
                    confidence=0.3,
                ),
            )
        return cast(
            T,
            AnswerOutput(
                answer=answer,
                citations=[Citation(claim=answer[:120], chunk_id=chunk_id)],
                insufficient_context=False,
                confidence=0.4,
            ),
        )
