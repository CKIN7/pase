"""Esquema inicial: documents, chunks, embedding_cache, booking_sessions.

Revision ID: 0001
Revises:
Create Date: 2026-12-03

Espejo de `providers/relational_store.py` (misma metadata): en producción
el esquema lo crea `alembic upgrade head`, no create_all.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("path", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("hash", sa.String(), nullable=False),
        sa.Column("seccion", sa.String(), nullable=False),
        sa.Column("idioma", sa.String(), nullable=False),
        sa.Column("vigente_desde", sa.String(), nullable=False),
    )
    op.create_table(
        "chunks",
        sa.Column("chunk_id", sa.String(), primary_key=True),
        sa.Column(
            "document_path",
            sa.String(),
            sa.ForeignKey("documents.path", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("breadcrumb", sa.Text(), nullable=False),
        sa.Column("seccion", sa.String(), nullable=False),
        sa.Column("idioma", sa.String(), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=False, server_default="{}"),
    )
    op.create_index("idx_chunks_tenant", "chunks", ["tenant_id"])
    op.create_table(
        "embedding_cache",
        sa.Column("cache_key", sa.String(), primary_key=True),
        sa.Column("vector", sa.Text(), nullable=False),
    )
    op.create_table(
        "booking_sessions",
        sa.Column("tenant_id", sa.String(), primary_key=True),
        sa.Column("session_id", sa.String(), primary_key=True),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("party_size", sa.Integer()),
        sa.Column("booking_date", sa.Text()),
        sa.Column("booking_time", sa.Text()),
        sa.Column("name", sa.Text()),
        sa.Column("contact", sa.Text()),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("booking_sessions")
    op.drop_table("embedding_cache")
    op.drop_index("idx_chunks_tenant", table_name="chunks")
    op.drop_table("chunks")
    op.drop_table("documents")
