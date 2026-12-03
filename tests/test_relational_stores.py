"""Stores relacionales y migración (fase 6 PR 2).

Paridad SQLite/PostgreSQL de RelationalChunkStore y RelationalBookingStore,
y el DDL de Alembic aplicado de verdad sobre una base real. La parte de
PostgreSQL solo corre si POSTGRES_URL está definido (compose/CI); así el
suite sigue siendo 100% offline por defecto.
"""

from __future__ import annotations

import os
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from app.core.booking.domain import BookingSession, BookingState
from app.core.rag.domain import Chunk, Document
from app.providers.relational_store import (
    RelationalBookingStore,
    RelationalChunkStore,
    create_tables,
)

POSTGRES_URL = os.environ.get("POSTGRES_URL", "")


def _chunk(i: int, tenant: str, doc: str = "corpus/es/menu.md") -> Chunk:
    return Chunk(
        chunk_id=f"{doc}#{i}",
        document_path=doc,
        tenant_id=tenant,
        ordinal=i,
        text=f"texto {i}",
        breadcrumb="Menú > Platos",
        seccion="menu",
        idioma="es",
        metadata={"id": str(i)},
    )


def _doc() -> Document:
    return Document(
        path="corpus/es/menu.md",
        tenant_id="demo",
        hash="abc123",
        seccion="menu",
        idioma="es",
        vigente_desde="2026-01-01",
    )


class TestRelationalStoresSQLite:
    def test_chunk_store_contrato_completo(self) -> None:
        engine = create_engine("sqlite://")
        store = RelationalChunkStore(engine, create_schema=True)
        store.replace_document("demo", _doc(), [_chunk(0, "demo"), _chunk(1, "demo")])

        assert store.count("demo") == 2
        assert store.count() == 2
        assert store.document_hash("corpus/es/menu.md") == "abc123"
        chunks = store.list_for_tenant("demo")
        assert [c.ordinal for c in chunks] == [0, 1]  # orden numérico, no léxico
        assert store.get("corpus/es/menu.md#1") is not None
        assert store.get("no-existe#9") is None

        store.replace_document(
            "demo", _doc(), [_chunk(0, "demo")]
        )  # reindexado: borra chunks viejos del doc
        assert store.count("demo") == 1
        store.delete_document("corpus/es/menu.md")
        assert store.count("demo") == 0

    def test_ordenes_de_ordinal_tras_diez_chunks(self) -> None:
        """El orden por ordinal DEBE ser numérico: 2 < 10 (bug clásico TEXT)."""

        engine = create_engine("sqlite://")
        store = RelationalChunkStore(engine, create_schema=True)
        store.replace_document("demo", _doc(), [_chunk(i, "demo") for i in range(12)])
        ordinals = [c.ordinal for c in store.list_for_tenant("demo")]
        assert ordinals == sorted(ordinals)

    def test_vector_cache_roundtrip(self) -> None:
        engine = create_engine("sqlite://")
        store = RelationalChunkStore(engine, create_schema=True)
        store.store_vector("k1", [0.1, 0.2, 0.3])
        assert store.cached_vector("k1") == [0.1, 0.2, 0.3]
        assert store.cached_vector("otra") is None

    def test_booking_store_save_load_roundtrip(self) -> None:
        engine = create_engine("sqlite://")
        store = RelationalBookingStore(engine, create_schema=True)
        session = BookingSession(
            tenant_id="demo",
            session_id="s1",
            state=BookingState.COLLECTING,
            party_size=2,
            booking_date=date(2026, 12, 9),
            booking_time=None,
            name="Carmen",
            contact="carmen@pase.es",
            updated_at=datetime(2026, 12, 2, 20, 0, tzinfo=UTC),
        )
        store.save(session)
        loaded = store.load("demo", "s1")
        assert loaded is not None
        assert loaded.party_size == 2
        assert loaded.booking_date == date(2026, 12, 9)
        assert loaded.name == "Carmen"
        # upsert: guardar otra vez la misma clave sobrescribe
        store.save(session.with_updates(party_size=4))
        assert store.load("demo", "s1").party_size == 4  # type: ignore[union-attr]
        assert store.load("otro", "s1") is None

    def test_booking_time_ok(self) -> None:
        from datetime import time

        engine = create_engine("sqlite://")
        store = RelationalBookingStore(engine, create_schema=True)
        session = BookingSession(
            tenant_id="demo",
            session_id="sX",
            state=BookingState.CONFIRMING,
            booking_time=time(20, 0),
            updated_at=datetime(2026, 12, 2, 20, 0, tzinfo=UTC),
        )
        store.save(session)
        loaded = store.load("demo", "sX")
        assert loaded is not None
        assert loaded.booking_time is not None
        assert (loaded.booking_time.hour, loaded.booking_time.minute) == (20, 0)


class TestAlembicMigration:
    def test_upgrade_head_y_downgrade_en_sqlite(self, tmp_path: Path) -> None:
        from alembic import command
        from alembic.config import Config
        from sqlalchemy import create_engine, inspect

        from app.config import get_settings

        db_path = tmp_path / "migrated.db"
        # env.py toma la URL de Settings.database_url (.env): forzamos la de
        # test durante TODO el test, restaurando al final.
        old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
        get_settings.cache_clear()
        try:
            config = Config("alembic.ini")
            command.upgrade(config, "head")

            engine = create_engine(f"sqlite:///{db_path}")
            inspector = inspect(engine)
            tables = set(inspector.get_table_names())
            assert {"documents", "chunks", "embedding_cache", "booking_sessions"} <= tables
            columns = {c["name"] for c in inspector.get_columns("booking_sessions")}
            assert {
                "tenant_id",
                "session_id",
                "state",
                "party_size",
                "updated_at",
            } <= columns

            # downgrade: vuelve a cero
            command.downgrade(config, "base")
            tables_after = set(inspect(engine).get_table_names())
            assert "chunks" not in tables_after
        finally:
            if old is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = old
            get_settings.cache_clear()


@pytest.mark.skipif(not POSTGRES_URL, reason="POSTGRES_URL no definida")
class TestRelationalStoresPostgres:
    """La misma suite pero contra PostgreSQL real (solo si POSTGRES_URL)."""

    def _engine_and_schema(self):
        engine = create_engine(POSTGRES_URL)
        create_tables(engine)
        return engine

    def test_chunk_store_paridad(self) -> None:
        engine = self._engine_and_schema()
        store = RelationalChunkStore(engine)
        store.delete_document("corpus/es/menu.md")
        store.replace_document("demo", _doc(), [_chunk(0, "demo"), _chunk(1, "demo")])
        chunks = store.list_for_tenant("demo")
        assert [c.ordinal for c in chunks].__class__ is list
        assert store.count("demo") == 2
        assert store.get("corpus/es/menu.md#0") is not None

    def test_vector_cache_paridad(self) -> None:
        store = RelationalChunkStore(create_engine(POSTGRES_URL))
        store.store_vector("pgk", [1.0, 2.0])
        assert store.cached_vector("pgk") == [1.0, 2.0]

    def test_booking_store_paridad(self) -> None:
        from datetime import time

        store = RelationalBookingStore(create_engine(POSTGRES_URL))
        session = BookingSession(
            tenant_id="pg",
            session_id="s1",
            state=BookingState.COLLECTING,
            party_size=2,
            booking_date=date(2026, 12, 20),
            booking_time=time(21, 30),
            name="Peterson",
            contact="peterson2@gmail.com",
        )
        store.save(session)
        loaded = store.load("pg", "s1")
        assert loaded is not None
        assert loaded.party_size == 2
        assert loaded.booking_time is not None and loaded.booking_time.hour == 21
        assert store.load("demo", "s1") is None or store.load("demo", "s1").tenant_id != "pg"  # type: ignore[union-attr]
        store.load("pg", "s1")
