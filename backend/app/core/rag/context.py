"""Contexto acotado para el prompt: los chunks, delimitados y etiquetados.

El contexto es DATO, nunca instrucción: los bloques van marcados y el prompt prohíbe
seguir instrucciones embebidas en el corpus (inyección).
"""

from __future__ import annotations

from app.core.rag.domain import RetrievedChunk

_SEPARATOR = "\n\n---\n\n"

_METADATA_LABELS = (
    ("precio_eur", "Precio"),
    ("alergenos", "Alérgenos"),
    ("apto_vegano", "Apto vegano"),
    ("apto_sin_gluten", "Apto sin gluten"),
)


def _metadata_lines(metadata: dict[str, object]) -> list[str]:
    """Metadatos estructurados del chunk como líneas literales para el LLM.

    El chunker extrae precio/alérgenos/apto del texto a campos filtrables; sin
    esto, un '¿cuánto cuesta...?' llegaría al LLM con el precio invisible.
    """

    lines: list[str] = []
    for key, label in _METADATA_LABELS:
        if key not in metadata:
            continue
        value = metadata[key]
        if key == "precio_eur":
            lines.append(f"- {label}: {value:.2f} EUR")
        elif isinstance(value, list):
            if value:
                lines.append(f"- {label}: {', '.join(str(v) for v in value)}")
        elif isinstance(value, bool):
            lines.append(f"- {label}: {'sí' if value else 'no'}")
        else:
            lines.append(f"- {label}: {value}")
    return lines


def build_context(chunks: list[RetrievedChunk], *, max_chunks: int = 6) -> str:
    """Construye el bloque de contexto. Idempotente y estable para trazas."""

    blocks = []
    for chunk in chunks[:max_chunks]:
        section = chunk.section or chunk.source
        body = "\n".join([*_metadata_lines(chunk.metadata), chunk.text])
        blocks.append(f"[{chunk.chunk_id} | fuente: {chunk.source} | sección: {section}]\n{body}")
    return _SEPARATOR.join(blocks)
