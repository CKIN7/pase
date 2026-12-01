"""Persistencia de sesiones de reserva en SQLite (stdlib, sin ORM).

Una fila por (tenant, session). `updated_at` la escribe el dominio; aquí solo
se serializan los campos.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, time
from pathlib import Path

from app.core.booking.domain import BookingSession, BookingState

_SCHEMA = """
CREATE TABLE IF NOT EXISTS booking_sessions (
    tenant_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    state TEXT NOT NULL,
    party_size INTEGER,
    booking_date TEXT,
    booking_time TEXT,
    name TEXT,
    contact TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, session_id)
);
"""


class SQLiteBookingStore:
    def __init__(self, db_path: str | Path) -> None:
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.executescript(_SCHEMA)

    def load(self, tenant_id: str, session_id: str) -> BookingSession | None:
        row = self._conn.execute(
            "SELECT state, party_size, booking_date, booking_time, name, contact, updated_at "
            "FROM booking_sessions WHERE tenant_id = ? AND session_id = ?",
            (tenant_id, session_id),
        ).fetchone()
        if row is None:
            return None
        state, party, raw_date, raw_time, name, contact, updated = row
        return BookingSession(
            tenant_id=tenant_id,
            session_id=session_id,
            state=BookingState(state),
            party_size=party,
            booking_date=date.fromisoformat(raw_date) if raw_date else None,
            booking_time=time.fromisoformat(raw_time) if raw_time else None,
            name=name,
            contact=contact,
            updated_at=datetime.fromisoformat(updated),
        )

    def save(self, session: BookingSession) -> None:
        self._conn.execute(
            """
            INSERT INTO booking_sessions
                (tenant_id, session_id, state, party_size, booking_date,
                 booking_time, name, contact, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(tenant_id, session_id) DO UPDATE SET
                state = excluded.state,
                party_size = excluded.party_size,
                booking_date = excluded.booking_date,
                booking_time = excluded.booking_time,
                name = excluded.name,
                contact = excluded.contact,
                updated_at = excluded.updated_at
            """,
            (
                session.tenant_id,
                session.session_id,
                session.state.value,
                session.party_size,
                session.booking_date.isoformat() if session.booking_date else None,
                session.booking_time.isoformat() if session.booking_time else None,
                session.name,
                session.contact,
                session.updated_at.isoformat(),
            ),
        )
        self._conn.commit()
