"""El contexto del LLM debe ver los metadatos estructurados del chunk.

Fallo real detectado por el eval (cite-003): el chunker extrae el precio a
metadata_json y lo quita del texto; el LLM respondía "no consta" para
'¿cuánto cuesta el menú degustación?' aunque el índice sabía el precio.
"""

from app.core.rag.context import build_context
from app.core.rag.domain import RetrievedChunk


def _chunk(metadata: dict[str, object], text: str = "Descripción del plato.") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="c_prueba",
        document_id="es/menu.md",
        tenant_id="demo",
        text=text,
        section="Carta > Menú degustación",
        score=0.8,
        metadata=metadata,
    )


def test_price_reaches_the_context() -> None:
    context = build_context([_chunk({"precio_eur": 48.0})])

    assert "Precio: 48.00 EUR" in context
    assert "Descripción del plato." in context


def test_allergens_list_reaches_the_context() -> None:
    context = build_context([_chunk({"alergenos": ["gluten", "lácteos"]})])

    assert "Alérgenos: gluten, lácteos" in context


def test_booleans_render_in_spanish() -> None:
    context = build_context([_chunk({"apto_vegano": True, "apto_sin_gluten": False})])

    assert "Apto vegano: sí" in context
    assert "Apto sin gluten: no" in context


def test_empty_allergen_list_is_omitted() -> None:
    context = build_context([_chunk({"alergenos": []})])

    assert "Alérgenos" not in context


def test_chunk_without_metadata_is_unchanged() -> None:
    context = build_context([_chunk({}, text="Solo texto.")])

    assert context.count("Solo texto.") == 1
    assert "Precio" not in context
