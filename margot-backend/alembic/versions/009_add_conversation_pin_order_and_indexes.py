"""Add pin_order and deterministic conversation indexes.

Revision ID: 009_conv_pin_order_indexes
Revises: 008_add_browser_workflow_index
Create Date: 2026-02-09

Adds:
- conversations.pin_order (nullable int)
- deterministic ordering indexes with id DESC tie-breakers
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "009_conv_pin_order_indexes"
down_revision: Union[str, tuple[str, str], None] = (
    "008_add_browser_workflow_index",
    "008_create_rag_documents",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("pin_order", sa.Integer(), nullable=True))

    # Recreate list indexes with deterministic tie-breakers.
    op.execute("DROP INDEX IF EXISTS idx_conversations_user_last_message")
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_conversations_user_last_message
        ON conversations (user_id, last_message_at DESC, id DESC)
        """
    )

    op.execute("DROP INDEX IF EXISTS idx_conversations_user_pinned")
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_conversations_user_pinned
        ON conversations (user_id, is_pinned DESC, pin_order ASC NULLS LAST, last_message_at DESC, id DESC)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_conversations_user_pinned")
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_conversations_user_pinned
        ON conversations (user_id, is_pinned DESC, last_message_at DESC)
        """
    )

    op.execute("DROP INDEX IF EXISTS idx_conversations_user_last_message")
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_conversations_user_last_message
        ON conversations (user_id, last_message_at DESC)
        """
    )

    op.drop_column("conversations", "pin_order")
