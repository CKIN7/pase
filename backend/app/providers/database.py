"""Construcción de stores de persistencia según DATABASE_URL.

Fase 6 PR 2: `sqlite:///...` conserva los stores stdlib de desarrollo;
`postgresql://...` monta los relacionales (SQLAlchemy Core) cuyo esquema
gestiona Alembic. Cambiar de motor es cambiar la URL, nunca el código.
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.config import Settings
from app.providers.relational_store import (
    RelationalBookingStore,
    RelationalChunkStore,
)
from app.providers.sqlite_booking_store import SQLiteBookingStore
from app.providers.sqlite_store import SQLiteChunkStore


def _engine(url_string: str) -> Engine:
    # pool_pre_ping: en PostgreSQL, conexiones dormidas del pool se
    # revalidan antes de usarse (los deploys del VPS no quedan mochos).
    return create_engine(url_string, pool_pre_ping=True)


def build_chunk_store(
    settings: Settings, *, create_schema: bool = False
) -> RelationalChunkStore | SQLiteChunkStore:
    if settings.database_url.startswith("postgresql"):
        return RelationalChunkStore(_engine(settings.database_url), create_schema=create_schema)
    return SQLiteChunkStore(settings.database_url.removeprefix("sqlite:///"))


def build_booking_store(
    settings: Settings, *, create_schema: bool = False
) -> RelationalBookingStore | SQLiteBookingStore:
    if settings.database_url.startswith("postgresql"):
        return RelationalBookingStore(_engine(settings.database_url), create_schema=create_schema)
    return SQLiteBookingStore(settings.database_url.removeprefix("sqlite:///"))
