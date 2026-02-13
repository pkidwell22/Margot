"""add_heartbeat_log_table

Revision ID: c5d6e7f8a9b0
Revises: b4c2d5e6f7a8
Create Date: 2026-02-12

Adds heartbeat_log table for exactly-once scheduled heartbeat execution tracking.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


revision: str = "c5d6e7f8a9b0"
down_revision: Union[str, None] = "b4c2d5e6f7a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Ensure pgcrypto is available for gen_random_uuid()
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.create_table(
        "heartbeat_log",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("scheduled_date_et", sa.Date(), nullable=False),
        sa.Column("scheduled_time", sa.String(10), nullable=False),
        sa.Column("status", sa.String(50), nullable=False),
        sa.Column(
            "claimed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("skip_reason", sa.String(255), nullable=True),
        sa.Column("checklist_hash", sa.String(64), nullable=True),
        sa.Column("response_summary", sa.Text(), nullable=True),
        sa.Column("notifications_sent", sa.Integer(), server_default="0", nullable=False),
        sa.Column("tool_calls_made", sa.Integer(), server_default="0", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("instance_id", sa.String(100), nullable=True),
        sa.Column(
            "correlation_id",
            UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=True,
        ),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scheduled_date_et", "scheduled_time", name="uq_heartbeat_slot"
        ),
    )

    op.create_index(
        "ix_heartbeat_log_executed_at",
        "heartbeat_log",
        [sa.text("executed_at DESC")],
    )
    op.create_index(
        "ix_heartbeat_log_status",
        "heartbeat_log",
        ["status"],
    )
    op.create_index(
        "ix_heartbeat_log_date_time",
        "heartbeat_log",
        [sa.text("scheduled_date_et DESC"), "scheduled_time"],
    )


def downgrade() -> None:
    op.drop_table("heartbeat_log")
