"""Parámetros de recuperación.

Cambiar cualquier valor exige `poe eval` y comparación con `eval/baseline.json`
(playbook/rag.md §3). No viven en .env a propósito: son decisiones de calidad, no de
despliegue.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievalParams:
    top_dense: int = 20  # resultados por rama densa
    top_sparse: int = 20  # resultados por rama BM25
    top_final: int = 6  # lo que entra al prompt (fase 2)
    rrf_k: int = 60  # constante de Reciprocal Rank Fusion
    min_score: float = 0.35  # mejor score denso por debajo → "no consta" sin LLM
    min_tokens_merge: int = 40  # bloques más cortos se fusionan con el siguiente

    def collection_name(self, tenant_id: str, model_slug: str, dim: int) -> str:
        slug = model_slug.replace("/", "_").replace(".", "-").lower()
        return f"chunks_{tenant_id}_{slug}_{dim}"


DEFAULT_PARAMS = RetrievalParams()
