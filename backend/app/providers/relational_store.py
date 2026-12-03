"""Repositorios relacionales (SQLAlchemy Core, sin ORM).

Fase 6 PR 2: el mismo código sirve SQLite (desarrollo) y PostgreSQL
(producción). El esquema vive aquí y Alembic (`migrations/`) emite el DDL
de ese mismo esquema, así que una columna nueva existe en ambos a la vez.

`documents/chunks/embedding_cache` = mismo contrato que `SQLiteChunkStore`
(BM25, `/api/search`, caché de embeddings); `booking_sessions` = mismo
contrato que `SQLiteBookingStore` (sesiones por tenant). Los vectores se
guardan como JSON textual: portable entre dialectos sin tipos binarios
(pgvector llega solo si las métricas de la fase 8 lo justifican).
"""

from __future__ import annotations

import json
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import (
    Column,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    delete,
    func,
    insert,
    select,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine

from app.core.booking.domain import BookingSession, BookingState
from app.core.rag.domain import Chunk, Document

metadata = MetaData()

documents = Table(
    "documents",
    metadata,
    Column("path", String, primary_key=True),
    Column("tenant_id", String, nullable=False),
    Column("hash", String, nullable=False),
    Column("seccion", String, nullable=False),
    Column("idioma", String, nullable=False),
    Column("vigente_desde", String, nullable=False),
)

chunks = Table(
    "chunks",
    metadata,
    Column("chunk_id", String, primary_key=True),
    Column(
        "document_path",
        String,
        ForeignKey("documents.path", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("tenant_id", String, nullable=False),
    Column("ordinal", Integer, nullable=False),
    Column("text", Text, nullable=False),
    Column("breadcrumb", Text, nullable=False),
    Column("seccion", String, nullable=False),
    Column("idioma", String, nullable=False),
    Column("metadata_json", Text, nullable=False, server_default="{}"),
)

Index("idx_chunks_tenant", chunks.c.tenant_id)

embedding_cache = Table(
    "embedding_cache",
    metadata,
    Column("cache_key", String, primary_key=True),
    Column("vector", Text, nullable=False),
)

booking_sessions = Table(
    "booking_sessions",
    metadata,
    Column("tenant_id", String, primary_key=True),
    Column("session_id", String, primary_key=True),
    Column("state", String, nullable=False),
    Column("party_size", Integer),
    Column("booking_date", Text),
    Column("booking_time", Text),
    Column("name", Text),
    Column("contact", Text),
    Column("updated_at", Text, nullable=False),
)


# ----------
# helpers
# ----------


def _on_conflict(engine: Engine, table: Table, values: dict[str, Any]) -> Any:
    """INSERT ... ON CONFLICT DO UPDATE con el dialecto que toque."""

    insert_postgres = pg_insert
    insert_sqlite = sqlite_insert
    constructor = insert_postgres if engine.dialect.name == "postgresql" else insert_sqlite
    stmt = constructor(table).values(**values)
    pk = [column.name for column in table.primary_key.columns]
    if any(name not in pk for name in values):
        set_ = {name: getattr(stmt.excluded, name) for name in values if name not in pk}
        return stmt.on_conflict_do_update(index_elements=pk, set_=set_)
    return stmt.on_conflict_do_nothing(index_elements=pk)


def create_tables(engine: Engine) -> None:
    """Crea el esquema completo. Para SQLite de desarrollo y tests unitarios.

    En producción lo crea `alembic upgrade head` (misma metadata), nunca
    este helper.
    """

    metadata.create_all(engine)


class RelationalChunkStore:
    """ChunkRepository (Protocol en retrieval) sobre cualquier dialecto."""

    def __init__(self, engine: Engine, *, create_schema: bool = False) -> None:
        self._engine = engine
        if create_schema:
            create_tables(engine)

    def close(self) -> None:
        self._engine.dispose()

    def document_hash(self, path: str) -> str | None:
        with self._engine.connect() as conn:
            row = conn.execute(select(documents.c.hash).where(documents.c.path == path)).first()
        return row[0] if row else None

    def replace_document(
        self,
        tenant_id: str,
        document: Document,
        list_of_chunks: list[Chunk],
    ) -> None:
        stmt_doc = _on_conflict(
            self._engine,
            documents,
            {
                "path": document.path,
                "tenant_id": tenant_id,
                "hash": document.hash,
                "seccion": document.seccion,
                "idioma": document.idioma,
                "vigente_desde": document.vigente_desde,
            },
        )
        with self._engine.begin() as conn:
            conn.execute(stmt_doc)
            conn.execute(delete(chunks).where(chunks.c.document_path == document.path))
            if list_of_chunks:
                conn.execute(
                    insert(chunks),
                    [
                        {
                            "chunk_id": chunk.chunk_id,
                            "document_path": chunk.document_path,
                            "tenant_id": chunk.tenant_id,
                            "ordinal": chunk.ordinal,
                            "text": chunk.text,
                            "breadcrumb": chunk.breadcrumb,
                            "seccion": chunk.seccion,
                            "idioma": chunk.idioma,
                            "metadata_json": json.dumps(chunk.metadata, ensure_ascii=False),
                        }
                        for chunk in list_of_chunks
                    ],
                )

    def delete_document(self, path: str) -> None:
        with self._engine.begin() as conn:
            # Explícito: el CASCADE del FK no corre con los FKs apagados de
            # SQLite y un delete quedado a medias corrompería el BM25.
            conn.execute(delete(chunks).where(chunks.c.document_path == path))
            conn.execute(delete(documents).where(documents.c.path == path))

    def list_for_tenant(self, tenant_id: str) -> list[Chunk]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                select(chunks)
                .where(chunks.c.tenant_id == tenant_id)
                .order_by(chunks.c.document_path, chunks.c.ordinal)
            ).all()
        return [self._row_to_chunk(row) for row in rows]

    def get(self, chunk_id: str) -> Chunk | None:
        with self._engine.connect() as conn:
            row = conn.execute(select(chunks).where(chunks.c.chunk_id == chunk_id)).first()
        return self._row_to_chunk(row) if row else None

    def count(self, tenant_id: str | None = None) -> int:
        stmt = select(func.count()).select_from(chunks)
        if tenant_id is not None:
            stmt = stmt.where(chunks.c.tenant_id == tenant_id)
        with self._engine.connect() as conn:
            return int(conn.execute(stmt).scalar_one())

    @staticmethod
    def _row_to_chunk(row: Any) -> Chunk:
        return Chunk(
            chunk_id=row.chunk_id,
            document_path=row.document_path,
            tenant_id=row.tenant_id,
            ordinal=int(row.ordinal),
            text=row.text,
            breadcrumb=row.breadcrumb,
            seccion=row.seccion,
            idioma=row.idioma,
            metadata=json.loads(row.metadata_json or "{}"),
        )

    # --- caché de embeddings ---

    def cached_vector(self, cache_key: str) -> list[float] | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                select(embedding_cache.c.vector).where(embedding_cache.c.cache_key == cache_key)
            ).first()
        if row is None:
            return None
        data = json.loads(row[0])
        return [float(item) for item in data]

    def store_vector(self, cache_key: str, vector: list[float]) -> None:
        stmt = _on_conflict(
            self._engine,
            embedding_cache,
            {"cache_key": cache_key, "vector": json.dumps(vector)},
        )
        with self._engine.begin() as conn:
            conn.execute(stmt)


class RelationalBookingStore:
    """Ports.booking_store.BookingSessionStore sobre cualquier dialecto."""

    def __init__(self, engine: Engine, *, create_schema: bool = False) -> None:
        self._engine = engine
        if create_schema:
            create_tables(engine)

    def load(self, tenant_id: str, session_id: str) -> BookingSession | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                select(booking_sessions).where(
                    booking_sessions.c.tenant_id == tenant_id,
                    booking_sessions.c.session_id == session_id,
                )
            ).first()
        if row is None:
            return None
        return BookingSession(
            tenant_id=row.tenant_id,
            session_id=row.session_id,
            state=BookingState(row.state),
            party_size=row.party_size,
            booking_date=(date.fromisoformat(row.booking_date) if row.booking_date else None),
            booking_time=(time.fromisoformat(row.booking_time) if row.booking_time else None),
            name=row.name,
            contact=row.contact,
            updated_at=datetime.fromisoformat(row.updated_at),
        )

    def save(self, session: BookingSession) -> None:
        stmt = _on_conflict(
            self._engine,
            booking_sessions,
            {
                "tenant_id": session.tenant_id,
                "session_id": session.session_id,
                "state": session.state.value,
                "party_size": session.party_size,
                "booking_date": (
                    session.booking_date.isoformat() if session.booking_date else None
                ),
                "booking_time": (
                    session.booking_time.isoformat() if session.booking_time else None
                ),
                "name": session.name,
                "contact": session.contact,
                "updated_at": session.updated_at.isoformat(),
            },
        )
        with self._engine.begin() as conn:
            conn.execute(stmt)
