"""Repositorio de chunks en SQLite (stdlib, sin ORM).

Alimenta BM25 y `/api/search`. La ingesta escribe aquí y en Qdrant de forma
idempotente: si el hash del documento no cambió, no se reindexa.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from app.core.rag.admin import DocumentInfo
from app.core.rag.domain import Chunk, Document

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    path TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    hash TEXT NOT NULL,
    seccion TEXT NOT NULL,
    idioma TEXT NOT NULL,
    vigente_desde TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id TEXT PRIMARY KEY,
    document_path TEXT NOT NULL REFERENCES documents(path) ON DELETE CASCADE,
    tenant_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    text TEXT NOT NULL,
    breadcrumb TEXT NOT NULL,
    seccion TEXT NOT NULL,
    idioma TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_chunks_tenant ON chunks(tenant_id);
CREATE TABLE IF NOT EXISTS embedding_cache (
    cache_key TEXT PRIMARY KEY,
    vector BLOB NOT NULL
);
"""


class SQLiteChunkStore:
    def __init__(self, db_path: str | Path) -> None:
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.executescript(_SCHEMA)

    def close(self) -> None:
        self._conn.close()

    # --- documentos ---

    def document_hash(self, path: str) -> str | None:
        row = self._conn.execute("SELECT hash FROM documents WHERE path = ?", (path,)).fetchone()
        return row[0] if row else None

    def replace_document(
        self,
        tenant_id: str,
        document: Document,
        chunks: list[Chunk],
    ) -> None:
        with self._conn:
            self._conn.execute("BEGIN")
            self._conn.execute(
                "INSERT OR REPLACE INTO documents"
                " (path, tenant_id, hash, seccion, idioma, vigente_desde)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    document.path,
                    tenant_id,
                    document.hash,
                    document.seccion,
                    document.idioma,
                    document.vigente_desde,
                ),
            )
            self._conn.execute("DELETE FROM chunks WHERE document_path = ?", (document.path,))
            self._conn.executemany(
                "INSERT INTO chunks (chunk_id, document_path, tenant_id, ordinal, text,"
                " breadcrumb, seccion, idioma, metadata_json)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        chunk.chunk_id,
                        chunk.document_path,
                        chunk.tenant_id,
                        chunk.ordinal,
                        chunk.text,
                        chunk.breadcrumb,
                        chunk.seccion,
                        chunk.idioma,
                        json.dumps(chunk.metadata, ensure_ascii=False),
                    )
                    for chunk in chunks
                ],
            )

    def delete_document(self, path: str) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM documents WHERE path = ?", (path,))

    # --- chunks ---

    def list_for_tenant(self, tenant_id: str) -> list[Chunk]:
        rows = self._conn.execute(
            "SELECT chunk_id, document_path, tenant_id, ordinal, text, breadcrumb,"
            " seccion, idioma, metadata_json FROM chunks WHERE tenant_id = ?"
            " ORDER BY document_path, ordinal",
            (tenant_id,),
        ).fetchall()
        return [self._row_to_chunk(row) for row in rows]

    def get(self, chunk_id: str) -> Chunk | None:
        row = self._conn.execute(
            "SELECT chunk_id, document_path, tenant_id, ordinal, text, breadcrumb,"
            " seccion, idioma, metadata_json FROM chunks WHERE chunk_id = ?",
            (chunk_id,),
        ).fetchone()
        return self._row_to_chunk(row) if row else None

    def count(self, tenant_id: str | None = None) -> int:
        if tenant_id is None:
            row = self._conn.execute("SELECT COUNT(*) FROM chunks").fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM chunks WHERE tenant_id = ?", (tenant_id,)
            ).fetchone()
        return int(row[0])

    @staticmethod
    def _row_to_chunk(row: tuple[Any, ...]) -> Chunk:
        metadata: dict[str, Any] = json.loads(row[8] or "{}")
        return Chunk(
            chunk_id=row[0],
            document_path=row[1],
            tenant_id=row[2],
            ordinal=int(row[3]),
            text=row[4],
            breadcrumb=row[5],
            seccion=row[6],
            idioma=row[7],
            metadata=metadata,
        )

    # --- administración (PR 4) ---

    def documents_for_tenant(self, tenant_id: str) -> list[DocumentInfo]:
        rows = self._conn.execute(
            """
            SELECT d.path, d.tenant_id, d.hash, d.seccion, d.idioma, d.vigente_desde,
                   COUNT(c.chunk_id) AS chunks
            FROM documents d
            LEFT JOIN chunks c ON c.document_path = d.path
            WHERE d.tenant_id = ?
            GROUP BY d.path
            ORDER BY d.path
            """,
            (tenant_id,),
        ).fetchall()
        return [
            DocumentInfo(
                path=row[0],
                tenant_id=row[1],
                hash=row[2],
                seccion=row[3],
                idioma=row[4],
                vigente_desde=row[5],
                chunks=int(row[6]),
            )
            for row in rows
        ]

    def chunks_for_document(self, tenant_id: str, document_path: str) -> list[Chunk]:
        rows = self._conn.execute(
            "SELECT chunk_id, document_path, tenant_id, ordinal, text, breadcrumb,"
            " seccion, idioma, metadata_json FROM chunks"
            " WHERE tenant_id = ? AND document_path = ? ORDER BY ordinal",
            (tenant_id, document_path),
        ).fetchall()
        return [self._row_to_chunk(row) for row in rows]

    # --- caché de embeddings ---

    def cached_vector(self, cache_key: str) -> list[float] | None:
        row = self._conn.execute(
            "SELECT vector FROM embedding_cache WHERE cache_key = ?", (cache_key,)
        ).fetchone()
        if row is None:
            return None
        data = json.loads(row[0])
        return [float(component) for component in data]

    def store_vector(self, cache_key: str, vector: list[float]) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO embedding_cache (cache_key, vector) VALUES (?, ?)",
                (cache_key, json.dumps(vector)),
            )
