"""add_flexible_scheduling_and_lifecycle

Revision ID: e7f8a9b0c1d2
Revises: d6e7f8a9b0c1
Create Date: 2026-02-17

LOBSTER-07: Adds flexible scheduling (interval/cron) and alert lifecycle
(acknowledge/resolve) to heartbeat watch tables.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e7f8a9b0c1d2"
down_revision: Union[str, None] = "d6e7f8a9b0c1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── heartbeat_watches: flexible scheduling ────────────────────────────
    op.add_column(
        "heartbeat_watches",
        sa.Column(
            "schedule_mode",
            sa.String(10),
            nullable=False,
            server_default="slot",
        ),
    )
    op.add_column(
        "heartbeat_watches",
        sa.Column("interval_minutes", sa.Integer(), nullable=True),
    )
    op.add_column(
        "heartbeat_watches",
        sa.Column("cron_expression", sa.String(100), nullable=True),
    )
    op.add_column(
        "heartbeat_watches",
        sa.Column("seed_message_template", sa.Text(), nullable=True),
    )

    # ── heartbeat_watch_state: interval tracking + alert lifecycle ────────
    op.add_column(
        "heartbeat_watch_state",
        sa.Column(
            "last_interval_run",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "heartbeat_watch_state",
        sa.Column(
            "acknowledged_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "heartbeat_watch_state",
        sa.Column(
            "resolved_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "heartbeat_watch_state",
        sa.Column("acknowledged_by", sa.String(100), nullable=True),
    )


def downgrade() -> None:
    # ── heartbeat_watch_state ─────────────────────────────────────────────
    op.drop_column("heartbeat_watch_state", "acknowledged_by")
    op.drop_column("heartbeat_watch_state", "resolved_at")
    op.drop_column("heartbeat_watch_state", "acknowledged_at")
    op.drop_column("heartbeat_watch_state", "last_interval_run")

    # ── heartbeat_watches ─────────────────────────────────────────────────
    op.drop_column("heartbeat_watches", "seed_message_template")
    op.drop_column("heartbeat_watches", "cron_expression")
    op.drop_column("heartbeat_watches", "interval_minutes")
    op.drop_column("heartbeat_watches", "schedule_mode")
