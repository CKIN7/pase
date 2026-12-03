"""Caché de embeddings.

Re-indexar durante el desarrollo no vuelve a llamar a la API si el texto no cambió:
`hash(modelo + task_type + dim + texto)` → vector. Con corpus de ~100 chunks, la
cuota del free tier no se roza nunca.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from typing import TYPE_CHECKING

import structlog

from app.core.errors import ProviderError
from app.core.ports.embedding import EmbeddingProvider
from app.providers.sqlite_store import SQLiteChunkStore

if TYPE_CHECKING:
    from app.providers.relational_store import RelationalChunkStore

log = structlog.get_logger(__name__)


class CachedEmbeddings:
    """Decorador transparente: el core no sabe que existe."""

    name = "cached"

    def __init__(
        self, inner: EmbeddingProvider, cache: RelationalChunkStore | SQLiteChunkStore
    ) -> None:
        self._inner = inner
        self._cache = cache
        self.model = inner.model
        self.dim = inner.dim

    def _key(self, text: str, task_type: str) -> str:
        digest = hashlib.sha256(
            json.dumps(
                [self._inner.name, self._inner.model, task_type, self._inner.dim, text],
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        return digest

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        result: list[list[float] | None] = [None] * len(texts)
        missing: list[int] = []
        for index, text in enumerate(texts):
            key = self._key(text, "document")
            vector = self._cache.cached_vector(key)
            if vector is None:
                missing.append(index)
            else:
                result[index] = vector

        if missing:
            fresh = await self._inner.embed_documents([texts[index] for index in missing])
            if len(fresh) != len(missing):
                raise ProviderError("el proveedor devolvió menos vectores que textos")
            for position, index in enumerate(missing):
                key = self._key(texts[index], "document")
                self._cache.store_vector(key, fresh[position])
                result[index] = fresh[position]
            log.info("embed.cache_miss", computed=len(missing), total=len(texts))
        else:
            log.info("embed.cache_hit", total=len(texts))

        return [vector or [] for vector in result]

    async def embed_query(self, text: str) -> list[float]:
        key = self._key(text, "query")
        vector = self._cache.cached_vector(key)
        if vector is not None:
            return vector
        fresh = await self._inner.embed_query(text)
        self._cache.store_vector(key, fresh)
        return fresh
