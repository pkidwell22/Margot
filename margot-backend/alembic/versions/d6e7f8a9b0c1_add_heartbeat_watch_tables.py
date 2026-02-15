"""add_heartbeat_watch_tables

Revision ID: d6e7f8a9b0c1
Revises: c5d6e7f8a9b0
Create Date: 2026-02-13

Adds heartbeat_watches, heartbeat_watch_state, and heartbeat_watch_events tables
for the persistent watch registry (HB-03).
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, ARRAY, JSONB


revision: str = "d6e7f8a9b0c1"
down_revision: Union[str, None] = "c5d6e7f8a9b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    # ── heartbeat_watches ────────────────────────────────────────────────
    op.create_table(
        "heartbeat_watches",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("watch_type", sa.String(50), nullable=False),
        sa.Column(
            "schedule_slots",
            ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("ARRAY['09:00','12:00','17:00','21:00']"),
        ),
        sa.Column("target", JSONB(), nullable=False),
        sa.Column("threshold_numeric", sa.Numeric(14, 4), nullable=True),
        sa.Column("threshold_text", sa.String(255), nullable=True),
        sa.Column("currency", sa.String(12), nullable=True),
        sa.Column("skill_name", sa.String(120), nullable=True),
        sa.Column(
            "cooldown_minutes",
            sa.Integer(),
            nullable=False,
            server_default="720",
        ),
        sa.Column(
            "hysteresis_pct",
            sa.Numeric(5, 2),
            nullable=False,
            server_default="0",
        ),
        sa.Column("prompt_override", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "idx_heartbeat_watches_user_enabled",
        "heartbeat_watches",
        ["user_id", "enabled"],
    )

    # ── heartbeat_watch_state ────────────────────────────────────────────
    op.create_table(
        "heartbeat_watch_state",
        sa.Column(
            "watch_id",
            UUID(as_uuid=True),
            sa.ForeignKey("heartbeat_watches.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("last_status", sa.String(50), nullable=True),
        sa.Column("last_observed_numeric", sa.Numeric(14, 4), nullable=True),
        sa.Column("last_observed_text", sa.Text(), nullable=True),
        sa.Column("last_reason", sa.Text(), nullable=True),
        sa.Column("last_evaluated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "consecutive_errors",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("watch_id"),
    )

    # ── heartbeat_watch_events ───────────────────────────────────────────
    op.create_table(
        "heartbeat_watch_events",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "watch_id",
            UUID(as_uuid=True),
            sa.ForeignKey("heartbeat_watches.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scheduled_date_et", sa.Date(), nullable=False),
        sa.Column("scheduled_time", sa.String(10), nullable=False),
        sa.Column("status", sa.String(50), nullable=False),
        sa.Column("observed_numeric", sa.Numeric(14, 4), nullable=True),
        sa.Column("observed_text", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "watch_id",
            "scheduled_date_et",
            "scheduled_time",
            name="uq_watch_slot",
        ),
    )

    op.create_index(
        "idx_watch_events_watch_date",
        "heartbeat_watch_events",
        ["watch_id", sa.text("scheduled_date_et DESC")],
    )


def downgrade() -> None:
    op.drop_table("heartbeat_watch_events")
    op.drop_table("heartbeat_watch_state")
    op.drop_table("heartbeat_watches")
