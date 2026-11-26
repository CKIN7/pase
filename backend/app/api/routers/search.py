"""Endpoint de diagnóstico de recuperación.

No lo usa el cliente: lo usamos nosotros (y la evaluación de la fase 3) para ver qué
recupera el índice y con qué score antes de que exista generación.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_deps
from app.deps import Deps

router = APIRouter()


@router.get("/search")
async def search(
    deps: Annotated[Deps, Depends(get_deps)],
    q: str = Query(min_length=1, max_length=500),
    tenant: str | None = None,
) -> dict[str, Any]:
    if deps.retrieval is None:
        raise HTTPException(
            status_code=503,
            detail={
                "error": {
                    "code": "retrieval_unavailable",
                    "message": (
                        "No hay embeddings configurados. Configura "
                        "EMBEDDINGS_PROVIDER=gemini con GEMINI_API_KEY y ejecuta poe ingest."
                    ),
                }
            },
        )

    tenant_id = tenant or deps.settings.default_tenant
    result = await deps.retrieval.retrieve(tenant_id, q)

    return {
        "tenant_id": tenant_id,
        "query": result.query,
        "best_dense_score": round(result.best_dense_score, 4),
        "below_threshold": result.below_threshold,
        "chunks": [
            {
                "chunk_id": chunk.chunk_id,
                "source": chunk.source,
                "section": chunk.section,
                "text": chunk.text,
                "score_dense": round(chunk.score, 4),
                "rank_dense": chunk.rank_dense,
                "rank_sparse": chunk.rank_sparse,
            }
            for chunk in result.chunks
        ],
    }
