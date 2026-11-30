"""Contenedor de dependencias construido por el composition root.

Vive fuera de `bootstrap` para que routers y tests puedan tiparlo sin ciclos.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings
from app.core.booking.flow import BookingFlow
from app.core.orchestrator import Orchestrator
from app.core.ports.llm import LLMProvider
from app.core.rag.retrieval import RetrievalEngine
from app.core.routing.router import IntentRouter


@dataclass(frozen=True)
class Deps:
    settings: Settings
    llm: LLMProvider
    orchestrator: Orchestrator
    retrieval: RetrievalEngine | None = None
    router: IntentRouter | None = None
    booking: BookingFlow | None = None
