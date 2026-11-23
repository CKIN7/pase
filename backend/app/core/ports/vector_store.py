"""Puerto de almacenamiento vectorial.

`core/` nunca importa `qdrant_client`: pide chunks y recibe dominio.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    document_id: str
    tenant_id: str
    text: str
    section: str | None
    score: float


class VectorStore(Protocol):
    name: str

    async def upsert(self, tenant_id: str, chunks: Sequence[RetrievedChunk]) -> None: ...

    async def search(
        self,
        tenant_id: str,
        query_vector: Sequence[float],
        *,
        limit: int,
    ) -> list[RetrievedChunk]: ...

    async def delete_document(self, tenant_id: str, document_id: str) -> None: ...

    async def count(self, tenant_id: str) -> int: ...
