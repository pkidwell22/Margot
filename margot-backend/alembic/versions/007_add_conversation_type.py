"""Add conversation_type to conversations table

Revision ID: 007_add_conversation_type
Revises: 006_add_coding_practices
Create Date: 2025-11-23

Adds conversation_type column to support different chat modes:
- 'main': Standard chat with Grok coordinator
- 'coding': Direct chat with Freya coding subagent (MiniMax-M2)
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '007_add_conversation_type'
down_revision: Union[str, None] = '006_add_coding_practices'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add conversation_type column with default 'main'
    op.add_column(
        'conversations',
        sa.Column(
            'conversation_type',
            sa.String(50),
            nullable=False,
            server_default='main'
        )
    )

    # Create index for filtering conversations by type
    op.create_index(
        'idx_conversations_type',
        'conversations',
        ['user_id', 'conversation_type']
    )


def downgrade() -> None:
    # Drop index
    op.drop_index('idx_conversations_type', table_name='conversations')

    # Drop column
    op.drop_column('conversations', 'conversation_type')
