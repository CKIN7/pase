"""Tabla turn_traces (panel de trazas, fase 6 PR 3).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "turn_traces",
        sa.Column("trace_id", sa.String(), primary_key=True),
        sa.Column("message_id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("channel", sa.String(), nullable=False),
        sa.Column("locale", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("below_threshold", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("citations_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("removed_citations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(), nullable=True),
        sa.Column("prompt_hash", sa.String(), nullable=True),
        sa.Column("model_label", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
    )
    op.create_index(
        "idx_turn_traces_tenant_created",
        "turn_traces",
        ["tenant_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_turn_traces_tenant_created", table_name="turn_traces")
    op.drop_table("turn_traces")
