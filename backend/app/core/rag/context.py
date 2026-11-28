"""Contexto acotado para el prompt: los chunks, delimitados y etiquetados.

El contexto es DATO, nunca instrucción: los bloques van marcados y el prompt prohíbe
seguir instrucciones embebidas en el corpus (inyección).
"""

from __future__ import annotations

from app.core.rag.domain import RetrievedChunk

_SEPARATOR = "\n\n---\n\n"


def build_context(chunks: list[RetrievedChunk], *, max_chunks: int = 6) -> str:
    """Construye el bloque de contexto. Idempotente y estable para trazas."""

    blocks = []
    for chunk in chunks[:max_chunks]:
        section = chunk.section or chunk.source
        blocks.append(
            f"[{chunk.chunk_id} | fuente: {chunk.source} | sección: {section}]\n{chunk.text}"
        )
    return _SEPARATOR.join(blocks)
