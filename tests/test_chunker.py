from app.core.rag.chunker import CorpusError, parse_document

MENU = """---
seccion: menu
idioma: es
vigente_desde: 2026-11-01
---

# Carta

Introducción de la carta.

## Raciones

### Tortilla de la casa
- Precio: 12,50 EUR
- Alérgenos: huevo
- Apto vegano: no
- Apto sin gluten: sí

Tortilla de patata con cebolla, jugosa.

### Ensalada de tomate
- Precio: 11,00 EUR
- Alérgenos: sin alérgenos declarados
- Apto vegano: sí

Tomate con aceite.
"""


def test_parse_document_extracts_frontmatter() -> None:
    parsed = parse_document(path="es/menu.md", tenant_id="demo", raw=MENU)

    doc = parsed.document
    assert doc.path == "es/menu.md"
    assert doc.seccion == "menu"
    assert doc.idioma == "es"
    assert doc.vigente_desde == "2026-11-01"
    assert doc.hash


def test_chunks_have_breadcrumb_and_deterministic_id() -> None:
    first = parse_document(path="es/menu.md", tenant_id="demo", raw=MENU)
    again = parse_document(path="es/menu.md", tenant_id="demo", raw=MENU)

    chunk = first.chunks[1]
    assert "Raciones" in chunk.breadcrumb
    assert "Tortilla de la casa" in chunk.breadcrumb
    assert chunk.text.startswith(chunk.breadcrumb)

    ids = [c.chunk_id for c in first.chunks]
    assert ids == [c.chunk_id for c in again.chunks]
    assert len(set(ids)) == len(ids), "ids duplicados"


def test_metadata_is_extracted_deterministically() -> None:
    parsed = parse_document(path="es/menu.md", tenant_id="demo", raw=MENU)

    tortilla = next(c for c in parsed.chunks if "Tortilla" in c.breadcrumb)
    assert tortilla.metadata["precio_eur"] == 12.50
    assert tortilla.metadata["alergenos"] == ["huevo"]
    assert tortilla.metadata["apto_vegano"] is False
    assert tortilla.metadata["apto_sin_gluten"] is True

    ensalada = next(c for c in parsed.chunks if "Ensalada" in c.breadcrumb)
    assert ensalada.metadata["alergenos"] == []
    assert ensalada.metadata["apto_vegano"] is True


def test_short_blocks_merge_with_next() -> None:
    raw = (
        """---
seccion: faq
idioma: es
---

## FAQ

### Pregunta corta
- Respuesta de una línea.

### Pregunta larga
"""
        + "Palabra " * 60
    )
    parsed = parse_document(path="es/faq.md", tenant_id="demo", raw=raw)

    # La pregunta corta se fusiona con la siguiente en un solo chunk.
    assert len(parsed.chunks) == 1


def test_missing_frontmatter_fails_fast() -> None:
    try:
        parse_document(path="x.md", tenant_id="demo", raw="# Sin frontmatter")
    except CorpusError as exc:
        assert "seccion" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("debió fallar")


def test_unsupported_locale_fails_fast() -> None:
    raw = "---\nseccion: menu\nidioma: fr\n---\n\n# Menu"
    try:
        parse_document(path="fr/menu.md", tenant_id="demo", raw=raw)
    except CorpusError as exc:
        assert "idioma" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("debió fallar")
