"""Caso de uso de ingesta.

Idempotente por hash de documento: si el contenido no cambió, no se re-llama a los
embeddings ni se toca Qdrant. Crea las colecciones que falten.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import structlog

from app.core.errors import ProviderError
from app.core.ports.embedding import EmbeddingProvider
from app.core.ports.vector_store import VectorStore
from app.core.rag.chunker import CorpusError, parse_document
from app.core.rag.domain import Chunk, Document

log = structlog.get_logger(__name__)

SUPPORTED_LOCALES = {"es", "en"}


@dataclass
class IngestReport:
    indexed: list[str]
    skipped: list[str]
    chunks: int
    tenants: set[str]

    def summary(self) -> str:
        lines = [f"documentos indexados: {len(self.indexed)} ({self.chunks} chunks)"]
        lines += [f"  + {path}" for path in self.indexed]
        if self.skipped:
            lines.append(f"sin cambios (omitidos): {len(self.skipped)}")
        for tenant in sorted(self.tenants):
            lines.append(f"tenant: {tenant}")
        return "\n".join(lines)


class ChunkWriter(Protocol):
    """Escritura de chunks (implementada por SQLiteChunkStore en providers)."""

    def document_hash(self, path: str) -> str | None: ...

    def replace_document(self, tenant_id: str, document: Document, chunks: list[Chunk]) -> None: ...


class IngestService:
    def __init__(
        self,
        *,
        corpus_root: Path,
        tenant_id: str,
        embeddings: EmbeddingProvider,
        vector_store: VectorStore,
        chunk_store: ChunkWriter,
    ) -> None:
        self._corpus_root = corpus_root
        self._tenant_id = tenant_id
        self._embeddings = embeddings
        self._vector_store = vector_store
        self._chunk_store = chunk_store

    async def run(self, *, force: bool = False) -> IngestReport:
        files = sorted(path for path in self._corpus_root.rglob("*.md") if path.is_file())
        if not files:
            raise CorpusError(f"corpus vacío: no hay .md en {self._corpus_root}")

        indexed: list[str] = []
        skipped: list[str] = []
        total_chunks = 0
        tenants: set[str] = set()

        await self._vector_store.ensure_collection(self._tenant_id)

        for path in files:
            relative = path.relative_to(self._corpus_root).as_posix()
            locale_dir = relative.split("/")[0]
            if locale_dir not in SUPPORTED_LOCALES:
                log.warning("ingest.unexpected_path", path=relative)
                continue

            raw = path.read_text(encoding="utf-8")
            parsed = parse_document(
                path=relative,
                tenant_id=self._tenant_id,
                raw=raw,
            )
            tenants.add(self._tenant_id)

            if not force and self._chunk_store.document_hash(relative) == parsed.document.hash:
                skipped.append(relative)
                continue

            vectors = await self._embeddings.embed_documents([c.text for c in parsed.chunks])
            retrieved = [chunk.as_retrieved(score=0.0) for chunk in parsed.chunks]
            await self._vector_store.upsert(self._tenant_id, retrieved, vectors)
            self._chunk_store.replace_document(self._tenant_id, parsed.document, parsed.chunks)

            indexed.append(relative)
            total_chunks += len(parsed.chunks)
            log.info(
                "ingest.indexed",
                path=relative,
                chunks=len(parsed.chunks),
                model=f"{self._embeddings.name}:{self._embeddings.model}",
            )

        zero = await self._vector_store.count_zero_vectors(self._tenant_id)
        if zero:
            raise ProviderError(
                f"ingesta verificada con {zero} vectores nulos en el índice: la rama "
                "densa rendiría 0 con cualquier consulta. Revisa la caché y el proveedor "
                "de embeddings y re-ejecuta con --force.",
                code="zero_vectors",
            )

        return IngestReport(
            indexed=indexed,
            skipped=skipped,
            chunks=total_chunks,
            tenants=tenants,
        )

    async def count(self) -> int:
        return await self._vector_store.count(self._tenant_id)
