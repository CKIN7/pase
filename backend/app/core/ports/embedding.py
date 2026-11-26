"""Puerto de embeddings.

Los prefijos/task_type de cada modelo viven en el adaptador, nunca en la ingesta:
es el fallo silencioso nº1 de los proyectos RAG y aquí está encapsulado.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class EmbeddingProvider(Protocol):
    name: str
    model: str
    dim: int

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...
