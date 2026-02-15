"""add_notification_events_cleanup_idx

Revision ID: b4c2d5e6f7a8
Revises: a3b1c2d4e5f6
Create Date: 2026-02-11

Adds created_at index on notification_events for daily maintenance cleanup.
"""

from typing import Sequence, Union

from alembic import op


revision: str = "b4c2d5e6f7a8"
down_revision: Union[str, None] = "a3b1c2d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_notification_events_created_at
        ON notification_events (created_at)
    """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_notification_events_created_at")
