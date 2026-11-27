"""Esquema de salida estructurada del respondedor.

El LLM propone; este modelo y el validador deciden qué sale al cliente.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Citation(BaseModel):
    """Afirmación + la fuente exacta de la que salió."""

    claim: str = Field(min_length=1, max_length=300)
    chunk_id: str = Field(min_length=3, max_length=64)


class AnswerOutput(BaseModel):
    """Contrato del JSON que el LLM debe devolver."""

    answer: str = Field(min_length=1, max_length=4000)
    citations: list[Citation] = Field(default_factory=list)
    insufficient_context: bool = False
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
