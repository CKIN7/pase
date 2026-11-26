"""Puertos: los contratos que el núcleo necesita de la infraestructura.

Regla de arquitectura: `core/` importa estos Protocol, nunca los SDKs.
"""

from app.core.ports.embedding import EmbeddingProvider
from app.core.ports.llm import Capabilities, LLMProvider, Message
from app.core.ports.scheduling import AvailabilityKind, AvailabilityResult, BookingRequest
from app.core.ports.vector_store import RetrievedChunk, VectorStore

__all__ = [
    "AvailabilityKind",
    "AvailabilityResult",
    "BookingRequest",
    "Capabilities",
    "EmbeddingProvider",
    "LLMProvider",
    "Message",
    "RetrievedChunk",
    "VectorStore",
]
