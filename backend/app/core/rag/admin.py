"""Vistas de administración de corpus (fase 6 PR 4).

Solo lectura para el panel/API de admin. El Protocol extiende a los repos
de chunks sin obligar al retrieval a conocerlo (division of labor).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from app.core.rag.domain import Chunk


@dataclass(frozen=True)
class DocumentInfo:
    """Estado de un documento indexado: qué guarda el runbook audita."""

    path: str
    tenant_id: str
    hash: str
    seccion: str
    idioma: str
    vigente_desde: str
    chunks: int


@runtime_checkable
class AdminChunkRepository(Protocol):
    """Firmas que añaden los stores para el panel de administración."""

    def documents_for_tenant(self, tenant_id: str) -> list[DocumentInfo]: ...

    def chunks_for_document(self, tenant_id: str, document_path: str) -> list[Chunk]: ...
