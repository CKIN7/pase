"""Fusión Reciprocal Rank Fusion.

score(d) = Σ 1/(rrf_k + rank_i(d)) sobre las ramas donde aparece d.
RRF no necesita calibrar escalas entre coseno y BM25: solo usa órdenes.
"""

from __future__ import annotations

from app.core.rag.domain import RetrievedChunk


def rrf_merge(
    dense: list[RetrievedChunk],
    sparse: list[RetrievedChunk],
    *,
    rrf_k: int,
    top_final: int,
) -> list[RetrievedChunk]:
    if rrf_k <= 0:
        raise ValueError("rrf_k debe ser > 0")
    if top_final <= 0:
        return []

    scores: dict[str, float] = {}
    best: dict[str, RetrievedChunk] = {}

    for rank, chunk in enumerate(dense, start=1):
        scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (rrf_k + rank)
        if chunk.chunk_id not in best:
            best[chunk.chunk_id] = chunk

    for rank, chunk in enumerate(sparse, start=1):
        scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (rrf_k + rank)
        existing = best.get(chunk.chunk_id)
        if existing is None:
            best[chunk.chunk_id] = chunk
        else:
            # Conserva los rangos de ambas ramas: la trazabilidad es gratuita aquí.
            best[chunk.chunk_id] = RetrievedChunk(
                chunk_id=existing.chunk_id,
                document_id=existing.document_id,
                tenant_id=existing.tenant_id,
                text=existing.text or chunk.text,
                section=existing.section or chunk.section,
                score=existing.score,
                rank_dense=existing.rank_dense or rank,
                rank_sparse=chunk.rank_sparse or rank,
                metadata=existing.metadata or chunk.metadata,
            )

    ordered_ids = sorted(scores, key=lambda cid: scores[cid], reverse=True)[:top_final]
    return [best[cid] for cid in ordered_ids]
