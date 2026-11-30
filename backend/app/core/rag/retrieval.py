"""Recuperación híbrida: denso (Qdrant) + léxico (BM25) → RRF → umbral.

Es un caso de uso de core: solo conoce puertos. El router HTTP, la ingesta y la fase 2
llaman a esto mismo.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

import structlog

from app.core.ports.embedding import EmbeddingProvider
from app.core.ports.vector_store import VectorStore
from app.core.rag.bm25 import BM25Index
from app.core.rag.domain import Chunk, RetrievalResult, RetrievedChunk
from app.core.rag.fusion import rrf_merge
from app.core.rag.params import DEFAULT_PARAMS, RetrievalParams

log = structlog.get_logger(__name__)


class ChunkRepository(Protocol):
    """Solo lectura: alimenta BM25. La ingesta escribe por su propio camino."""

    def list_for_tenant(self, tenant_id: str) -> list[Chunk]: ...


class RetrievalEngine:
    def __init__(
        self,
        *,
        embeddings: EmbeddingProvider,
        vector_store: VectorStore,
        chunk_repository: ChunkRepository,
        params: RetrievalParams = DEFAULT_PARAMS,
    ) -> None:
        self._embeddings = embeddings
        self._vector_store = vector_store
        self._chunk_repository = chunk_repository
        self._params = params

    async def retrieve(self, tenant_id: str, query: str) -> RetrievalResult:
        query = query.strip()
        if not query:
            return RetrievalResult(
                query=query, chunks=[], best_dense_score=0.0, below_threshold=True
            )

        query_vector = await self._embeddings.embed_query(query)

        dense_hits = await self._vector_store.search(
            tenant_id,
            query_vector,
            limit=self._params.top_dense,
        )
        chunks = self._chunk_repository.list_for_tenant(tenant_id)
        sparse_chunks = self._sparse_search(chunks, query)

        # Los metadatos (precio, alérgenos, apto vegano/sin gluten) viven fuera del
        # texto del chunk: se unen aquí para que el contexto del LLM los vea. SQLite
        # es la fuente de verdad; Qdrant queda como índice de vectores puro.
        metadata_by_id = {c.chunk_id: c.metadata for c in chunks}
        dense = [
            RetrievedChunk(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                tenant_id=chunk.tenant_id,
                text=chunk.text,
                section=chunk.section,
                score=chunk.score,
                rank_dense=rank,
                metadata=metadata_by_id.get(chunk.chunk_id, {}),
            )
            for rank, chunk in enumerate(dense_hits, start=1)
        ]

        merged = rrf_merge(
            dense,
            sparse_chunks,
            rrf_k=self._params.rrf_k,
            top_final=self._params.top_final,
        )

        best_dense = dense[0].score if dense else 0.0
        below_threshold = best_dense < self._params.min_score

        log.info(
            "retrieval.done",
            tenant_id=tenant_id,
            query_chars=len(query),
            dense=len(dense),
            sparse=len(sparse_chunks),
            merged=len(merged),
            best_dense_score=round(best_dense, 4),
            below_threshold=below_threshold,
        )
        return RetrievalResult(
            query=query,
            chunks=merged,
            best_dense_score=best_dense,
            below_threshold=below_threshold,
        )

    def _sparse_search(self, chunks: Sequence[Chunk], query: str) -> list[RetrievedChunk]:
        index = BM25Index(list(chunks))
        hits = index.search(query, limit=self._params.top_sparse)
        return [
            RetrievedChunk(
                chunk_id=chunks[chunk_index].chunk_id,
                document_id=chunks[chunk_index].document_path,
                tenant_id=chunks[chunk_index].tenant_id,
                text=chunks[chunk_index].text,
                section=chunks[chunk_index].breadcrumb,
                score=score,
                rank_sparse=rank,
                metadata=dict(chunks[chunk_index].metadata),
            )
            for rank, (chunk_index, score) in enumerate(hits, start=1)
        ]
