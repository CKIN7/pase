"""Adaptador de embeddings de Gemini.

`task_type` es el mecanismo de prefijos asimétricos de este modelo: DOCUMENT al
indexar y QUERY al consultar. Si algún día se cambia de proveedor, el nuevo adaptador
declara su propio mecanismo y la ingesta no se entera.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import structlog
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from app.core.errors import ProviderError

log = structlog.get_logger(__name__)

_BATCH_SIZE = 50


class GeminiEmbeddings:
    name = "gemini"

    def __init__(self, *, api_key: str, model: str, dim: int) -> None:
        if not api_key:
            raise ProviderError(
                "GEMINI_API_KEY no está configurada; no se pueden calcular embeddings.",
                code="missing_api_key",
            )
        self._client = genai.Client(api_key=api_key)
        self.model = model
        self.dim = dim

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return await self._embed(list(texts), task_type="RETRIEVAL_DOCUMENT")

    async def embed_query(self, text: str) -> list[float]:
        (vector,) = await self._embed([text], task_type="RETRIEVAL_QUERY")
        return vector

    async def _embed(self, texts: list[str], *, task_type: str) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _BATCH_SIZE):
            batch = texts[start : start + _BATCH_SIZE]
            response = await self._request(batch, task_type)
            embeddings = response.embeddings or []
            if len(embeddings) != len(batch):
                raise ProviderError(
                    f"gemini devolvió {len(embeddings)} vectores para {len(batch)} textos"
                )
            vectors.extend(
                list(embedding.values) if embedding.values else [] for embedding in embeddings
            )
        wrong_dim = [len(v) for v in vectors if len(v) != self.dim]
        if wrong_dim:
            raise ProviderError(
                f"dimensión inesperada {wrong_dim[0]} (esperada {self.dim}); "
                "revisa EMBEDDING_DIM o reindexa en una colección nueva."
            )
        return vectors

    @retry(
        retry=retry_if_exception_type((genai_errors.APIError,)),
        stop=stop_after_attempt(4),
        wait=wait_exponential_jitter(initial=1, max=10),
        reraise=True,
    )
    async def _request(self, batch: list[str], task_type: str) -> Any:
        log.debug("gemini.embed", texts=len(batch), task_type=task_type)
        try:
            return await self._client.aio.models.embed_content(
                model=self.model,
                contents=batch,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=self.dim,
                ),
            )
        except genai_errors.APIError as exc:
            log.warning("gemini.embed_error", code=getattr(exc, "code", None))
            raise ProviderError(f"embeddings de Gemini fallaron: {exc}") from exc
