"""Dominio de RAG: chunk y resultados de recuperación.

Los tipos viven aquí para que core/providers/api compartan vocabulario sin acoplarse.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Document:
    """Un archivo de `corpus/` ya parseado."""

    path: str  # ruta relativa al corpus, p.ej. "es/menu.md"
    tenant_id: str
    seccion: str
    idioma: str
    vigente_desde: str
    hash: str


@dataclass(frozen=True)
class Chunk:
    """Unidad indexable: un bloque bajo un encabezado, con su breadcrumb y metadatos."""

    chunk_id: str
    document_path: str
    tenant_id: str
    ordinal: int
    text: str
    breadcrumb: str  # "Carta > Raciones > Paella de marisco"
    seccion: str
    idioma: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_retrieved(self, score: float) -> RetrievedChunk:
        return RetrievedChunk(
            chunk_id=self.chunk_id,
            document_id=self.document_path,
            tenant_id=self.tenant_id,
            text=self.text,
            section=self.breadcrumb,
            score=score,
            metadata=dict(self.metadata),
        )


@dataclass(frozen=True)
class RetrievedChunk:
    """Lo que un buscador devuelve. `source` es legible, `chunk_id` es verificable."""

    chunk_id: str
    document_id: str
    tenant_id: str
    text: str
    section: str | None
    score: float
    rank_dense: int | None = None
    rank_sparse: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def source(self) -> str:
        base = self.document_id.rsplit("/", 1)[-1] if "/" in self.document_id else self.document_id
        return base


@dataclass(frozen=True)
class RetrievalResult:
    """Resultado de una búsqueda híbrida. `best_dense_score` gobierna el umbral."""

    query: str
    chunks: list[RetrievedChunk]
    best_dense_score: float
    below_threshold: bool
