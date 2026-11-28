"""Adaptador de Gemini como LLM de respuesta.

`structured()` usa controlled generation con el schema de Pydantic; si el JSON no
valida, repara una vez pasándole el error al modelo. `stream()` transmite texto.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import TypeVar

import structlog
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential_jitter

from app.core.ports.llm import Capabilities, Message

log = structlog.get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


class GeminiLLM:
    name = "gemini"

    def __init__(self, *, api_key: str, model: str) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY no configurada para el proveedor gemini")
        self._client = genai.Client(api_key=api_key)
        self.model = model
        self.capabilities = Capabilities(
            streaming=True,
            structured_output=True,
            tools=True,
            max_context_tokens=1_048_576,
        )

    def _contents(self, messages: Sequence[Message]) -> list[types.Content]:
        role_map = {"system": "user", "user": "user", "assistant": "model"}
        return [
            types.Content(role=role_map.get(m.role, "user"), parts=[types.Part(text=m.content)])
            for m in messages
        ]

    @retry(
        retry=retry_if_exception_type((genai_errors.APIError,)),
        stop=stop_after_attempt(3),
        wait=wait_exponential_jitter(initial=1, max=8),
        reraise=True,
    )
    async def structured(
        self,
        *,
        system: str,
        user: str,
        schema_model: type[T],
        temperature: float = 0.0,
        max_repair_attempts: int = 1,
    ) -> T:
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=schema_model,
        )
        try:
            response = await self._client.aio.models.generate_content(
                model=self.model, contents=user, config=config
            )
        except genai_errors.APIError as exc:
            log.warning("gemini.structured_error", code=getattr(exc, "code", None))
            raise

        text = (response.text or "").strip()
        if not text:
            raise ValueError("gemini devolvió respuesta vacía en modo estructurado")

        parsed = self._parse(text, schema_model)
        if parsed is not None:
            return parsed

        # Reparación: el JSON no valida → reintenta mostrándole el error.
        repair_prompt = (
            f"{user}\n\nTu respuesta anterior fue:\n{text}\n\n"
            "No validó el esquema. Devuelve SOLO el JSON corregido, sin texto adicional."
        )
        log.warning("gemini.structured_repair")
        response = await self._client.aio.models.generate_content(
            model=self.model, contents=repair_prompt, config=config
        )
        text = (response.text or "").strip()
        parsed = self._parse(text, schema_model)
        if parsed is None:
            raise ValueError(f"gemini no devolvió JSON válido tras reparación: {text[:200]}")
        return parsed

    def _parse(self, text: str, schema_model: type[T]) -> T | None:
        try:
            return schema_model.model_validate_json(text)
        except Exception:  # noqa: BLE001 - el repair decide si es recuperable
            return None

    async def stream(
        self,
        messages: Sequence[Message],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        system = "\n".join(m.content for m in messages if m.role == "system")
        user = "\n".join(m.content for m in messages if m.role != "system")
        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=self.model,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system or None,
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                ),
            )
            async for chunk in stream:
                if chunk.text:
                    yield chunk.text
        except genai_errors.APIError as exc:
            log.warning("gemini.stream_error", code=getattr(exc, "code", None))
            raise
