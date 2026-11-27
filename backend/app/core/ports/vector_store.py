"""Puerto de almacenamiento vectorial.

`core/` nunca importa `qdrant_client`: pide chunks y recibe dominio. El tipo
`RetrievedChunk` vive en `core.rag.domain` (fuente única) y aquí solo se re-exporta.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from app.core.rag.domain import RetrievedChunk

__all__ = ["RetrievedChunk", "VectorStore"]


class VectorStore(Protocol):
    name: str

    async def ensure_collection(self, tenant_id: str) -> None: ...

    async def upsert(
        self,
        tenant_id: str,
        chunks: Sequence[RetrievedChunk],
        vectors: Sequence[Sequence[float]],
    ) -> None: ...

    async def search(
        self,
        tenant_id: str,
        query_vector: Sequence[float],
        *,
        limit: int,
    ) -> list[RetrievedChunk]: ...

    async def count_zero_vectors(self, tenant_id: str) -> int:
        """Puntos cuyo vector es todo ceros (corrupción silenciosa).

        Un vector nulo rinde coseno 0 con cualquier consulta: la rama densa muere sin
        error visible. La ingesta lo verifica al terminar y falla si lo encuentra.
        """

        ...

    async def delete_document(self, tenant_id: str, document_id: str) -> None: ...

    async def count(self, tenant_id: str) -> int: ...
