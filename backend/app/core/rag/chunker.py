"""Chunking estructural de Markdown.

Reglas (playbook/rag.md §2):
- Se corta por encabezado, nunca por caracteres.
- Cada chunk hereda el breadcrumb de encabezados para no ser recuperable a ciegas.
- Metadatos declarados como viñetas ("Precio:", "Alérgenos:", "Apto vegano:", ...)
  se extraen de forma determinista: el filtro por precio o alérgeno es código, no LLM.
- `chunk_id` es determinista: mismo texto → mismo id → las citas guardadas no caducan.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any

import yaml

from app.core.rag.domain import Chunk, Document

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
# Claves de metadato que un restaurante declara por viñeta. Literal, sin inferencia.
_METADATA_KEYS: dict[str, str] = {
    "precio": "precio_eur",
    "price": "precio_eur",
    "alérgenos": "alergenos",
    "alergenos": "alergenos",
    "allergens": "alergenos",
    "apto vegano": "apto_vegano",
    "vegan": "apto_vegano",
    "apto sin gluten": "apto_sin_gluten",
    "gluten-free": "apto_sin_gluten",
}

_PRICE_RE = re.compile(r"(\d+[\.,]\d{1,2})")


class CorpusError(ValueError):
    pass


@dataclass(frozen=True)
class ParsedDocument:
    document: Document
    chunks: list[Chunk]


def parse_document(
    *,
    path: str,
    tenant_id: str,
    raw: str,
) -> ParsedDocument:
    """Parsea frontmatter + cuerpo y produce el documento y sus chunks."""

    body, frontmatter = _split_frontmatter(raw)
    seccion = str(frontmatter.get("seccion", "")).strip()
    idioma = str(frontmatter.get("idioma", "")).strip().lower()
    vigente = str(frontmatter.get("vigente_desde", "")).strip()

    if not seccion:
        raise CorpusError(f"{path}: falta 'seccion' en el frontmatter")
    if idioma not in {"es", "en"}:
        raise CorpusError(f"{path}: 'idioma' debe ser es|en, es '{idioma or '<vacío>'}'")

    document = Document(
        path=path,
        tenant_id=tenant_id,
        seccion=seccion,
        idioma=idioma,
        vigente_desde=vigente,
        hash=_content_hash(raw),
    )

    blocks = _split_blocks(body)
    chunks: list[Chunk] = []
    for ordinal, (_level, title_breadcrumb, text) in enumerate(blocks):
        merged, metadata = _extract_metadata(title_breadcrumb, text)
        chunk = Chunk(
            chunk_id=_chunk_id(path, ordinal, merged),
            document_path=path,
            tenant_id=tenant_id,
            ordinal=ordinal,
            text=merged,
            breadcrumb=title_breadcrumb,
            seccion=seccion,
            idioma=idioma,
            metadata=metadata,
        )
        chunks.append(chunk)

    return ParsedDocument(document=document, chunks=chunks)


def _split_frontmatter(raw: str) -> tuple[str, dict[str, Any]]:
    match = _FRONTMATTER_RE.match(raw)
    if not match:
        return raw.strip(), {}
    data = yaml.safe_load(match.group(1)) or {}
    if not isinstance(data, dict):
        raise CorpusError("frontmatter no es un mapping YAML")
    return raw[match.end() :].strip(), data


def _split_blocks(body: str) -> list[tuple[int, str, str]]:
    """Devuelve (nivel, breadcrumb, texto) por bloque de encabezado.

    Los encabezados de nivel 1 son el título del documento: aportan al breadcrumb pero
    no abren chunk propio. Los bloques más cortos que `min_tokens_merge` se fusionan
    con el siguiente SOLO si comparten nivel y no llevan metadatos: un plato con
    precio y alérgenos es una unidad autónoma aunque sea breve.
    """

    blocks: list[tuple[int, list[str], str]] = []  # (nivel, jerarquía, texto)
    breadcrumb: list[str] = []
    current: tuple[int, list[str], list[str]] | None = None

    for line in body.splitlines():
        heading = _HEADING_RE.match(line)
        if heading:
            if current is not None:
                blocks.append((current[0], list(current[1]), "\n".join(current[2]).strip()))
            level, title = len(heading.group(1)), heading.group(2).strip()
            if level == 1:
                breadcrumb = [title] if title else []
            else:
                breadcrumb = [*breadcrumb[: level - 1], title]
            current = (level, list(breadcrumb), [])
        elif current is not None:
            current[2].append(line)

    if current is not None:
        blocks.append((current[0], list(current[1]), "\n".join(current[2]).strip()))

    merged: list[tuple[int, str, str]] = []
    pending: tuple[int, str, str] | None = None
    for level, titles, text in blocks:
        if not text:
            continue
        crumb = " > ".join(part for part in titles if part)
        entry = (level, crumb, text)
        if (
            pending is not None
            and _token_count(pending[2]) < 40
            and pending[0] == level
            and not _extract_metadata(pending[1], pending[2])[1]
        ):
            # El bloque corto se fusiona con el siguiente y ese lo sustituye:
            # un fragmento sin contexto no se indexa solo.
            entry = (level, crumb, f"{pending[2]}\n\n{text}")
            merged[-1] = entry
        else:
            merged.append(entry)
        pending = entry
    return merged


def _extract_metadata(breadcrumb: str, text: str) -> tuple[str, dict[str, Any]]:
    """Quita las viñetas de metadato del texto y las devuelve estructuradas."""

    metadata: dict[str, Any] = {}
    kept: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("- "):
            kept.append(line)
            continue
        content = stripped[2:]
        if ":" not in content:
            kept.append(line)
            continue
        key_raw, value_raw = content.split(":", 1)
        key = _METADATA_KEYS.get(key_raw.strip().lower())
        if key is None:
            kept.append(line)
            continue
        value = value_raw.strip()
        if key == "precio_eur":
            match = _PRICE_RE.search(value)
            if match:
                metadata[key] = float(match.group(1).replace(",", "."))
        elif key == "alergenos":
            lowered = value.lower()
            if lowered in {
                "ninguno",
                "no consta",
                "sin alérgenos declarados",
                "no allergens declared",
                "none declared",
            }:
                metadata[key] = []
            else:
                metadata[key] = [
                    item.strip().lower() for item in re.split(r",|y\b", value) if item.strip()
                ]
        else:
            metadata[key] = value.lower() in {"sí", "si", "yes", "true", "1"}
        # La línea de metadato no se descarta: se conserva porque también es texto
        # citable. Solo se reordena al final en la extracción de citar.
    kept_text = "\n".join(kept).strip()
    return f"{breadcrumb}\n\n{kept_text}".strip() if kept_text else breadcrumb, metadata


def _token_count(text: str) -> int:
    return len(re.findall(r"\w+", text))


def _chunk_id(path: str, ordinal: int, text: str) -> str:
    digest = hashlib.sha256(f"{path}|{ordinal}|{text}".encode()).hexdigest()
    return f"c_{digest[:10]}"


def _content_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()
