"""Adaptador de Qdrant.

`core/` nunca importa `qdrant_client`: pide chunks al puerto y recibe dominio. El
nombre de colección incluye modelo y dimensión para que cambiar de modelo no mezcle
vectores incompatibles (ADR 0002, trampas de AGENTS.md).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

import structlog
from qdrant_client import AsyncQdrantClient, models
from tenacity import retry, stop_after_attempt, wait_exponential_jitter

from app.core.errors import ProviderError
from app.core.rag.domain import RetrievedChunk

log = structlog.get_logger(__name__)


class QdrantStore:
    name = "qdrant"

    def __init__(
        self,
        *,
        url: str,
        prefix: str,
        model_slug: str,
        dim: int,
    ) -> None:
        self._client = AsyncQdrantClient(url=url, timeout=10)
        self._prefix = prefix
        self._model_slug = model_slug
        self._dim = dim

    def collection_name(self, tenant_id: str) -> str:
        slug = self._model_slug.replace("/", "_").replace(".", "-").lower()
        return f"{self._prefix}_{tenant_id}_{slug}_{self._dim}"

    async def ensure_collection(self, tenant_id: str) -> None:
        name = self.collection_name(tenant_id)
        exists = await self._client.collection_exists(name)
        if exists:
            return
        log.info("qdrant.create_collection", collection=name, dim=self._dim)
        await self._client.create_collection(
            collection_name=name,
            vectors_config=models.VectorParams(
                size=self._dim,
                distance=models.Distance.COSINE,
            ),
        )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential_jitter(initial=1, max=8), reraise=True)
    async def upsert(
        self,
        tenant_id: str,
        chunks: Sequence[RetrievedChunk],
        vectors: Sequence[Sequence[float]],
    ) -> None:
        """`chunks` e `vectors` van emparejados por índice (contrato de ingesta)."""

        if len(chunks) != len(vectors):
            raise ProviderError("chunks y vectores desalineados en upsert")
        if not chunks:
            return
        points = [
            models.PointStruct(
                # Qdrant solo acepta enteros o UUID como id de punto; derivamos un
                # UUID determinista del chunk_id para que el upsert sea idempotente.
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, chunk.chunk_id)),
                vector=list(vector),
                payload={
                    "chunk_id": chunk.chunk_id,
                    "document_id": chunk.document_id,
                    "tenant_id": chunk.tenant_id,
                    "text": chunk.text,
                    "section": chunk.section,
                },
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        await self._client.upsert(
            collection_name=self.collection_name(tenant_id),
            points=points,
            wait=True,
        )

    async def search(
        self,
        tenant_id: str,
        query_vector: Sequence[float],
        *,
        limit: int,
    ) -> list[RetrievedChunk]:
        if limit <= 0:
            return []
        try:
            response = await self._client.query_points(
                collection_name=self.collection_name(tenant_id),
                query=list(query_vector),
                limit=limit,
                query_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="tenant_id",
                            match=models.MatchValue(value=tenant_id),
                        )
                    ]
                ),
            )
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"búsqueda en Qdrant falló: {exc}") from exc

        return [
            RetrievedChunk(
                chunk_id=(hit.payload or {}).get("chunk_id", str(hit.id)),
                document_id=(hit.payload or {}).get("document_id", ""),
                tenant_id=tenant_id,
                text=(hit.payload or {}).get("text", ""),
                section=(hit.payload or {}).get("section"),
                score=hit.score,
            )
            for hit in response.points
        ]

    async def count_zero_vectors(self, tenant_id: str) -> int:
        name = self.collection_name(tenant_id)
        total = 0
        offset: models.ExtendedPointId | None = None
        while True:
            points, offset = await self._client.scroll(
                collection_name=name,
                limit=256,
                offset=offset,
                with_vectors=True,
                scroll_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="tenant_id",
                            match=models.MatchValue(value=tenant_id),
                        )
                    ]
                ),
            )
            for point in points:
                vector = point.vector or []
                if all(component == 0.0 for component in vector):
                    total += 1
            if offset is None or not points:
                break
        return total

    async def delete_document(self, tenant_id: str, document_id: str) -> None:
        await self._client.delete(
            collection_name=self.collection_name(tenant_id),
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="document_id",
                            match=models.MatchValue(value=document_id),
                        )
                    ]
                )
            ),
        )

    async def count(self, tenant_id: str) -> int:
        result = await self._client.count(
            collection_name=self.collection_name(tenant_id),
            count_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="tenant_id",
                        match=models.MatchValue(value=tenant_id),
                    )
                ]
            ),
            exact=True,
        )
        return result.count
