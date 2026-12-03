"""Contenedor de dependencias construido por el composition root.

Vive fuera de `bootstrap` para que routers y tests puedan tiparlo sin ciclos.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.config import Settings
from app.core.booking.flow import BookingFlow
from app.core.orchestrator import Orchestrator
from app.core.ports.embedding import EmbeddingProvider
from app.core.ports.llm import LLMProvider
from app.core.ports.tenant import TenantDirectory
from app.core.ports.vector_store import VectorStore
from app.core.rag.admin import AdminChunkRepository
from app.core.rag.retrieval import RetrievalEngine
from app.core.routing.router import IntentRouter
from app.providers.trace_store import TraceStore


@dataclass(frozen=True)
class Deps:
    settings: Settings
    llm: LLMProvider
    orchestrator: Orchestrator
    retrieval: RetrievalEngine | None = None
    router: IntentRouter | None = None
    booking: BookingFlow | None = None
    # Multi-tenant (fase 6 PR 0): factoría de BookingFlow por tenant_id y
    # directorio para resolver la cabecera X-Tenant.
    booking_factory: Callable[[str], BookingFlow | None] | None = None
    tenant_directory: TenantDirectory | None = None
    # Panel de trazas (fase 6 PR 3): ver listado/detalle de turnos.
    trace_store: TraceStore | None = None
    # Admin de corpus (PR 4): reindex usa estos tres.
    vector_store: VectorStore | None = None
    embeddings: EmbeddingProvider | None = None
    chunk_store: AdminChunkRepository | None = None
