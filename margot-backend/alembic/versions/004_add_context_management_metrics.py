"""Add context management metrics to conversations table

Revision ID: 004_add_context_metrics
Revises: 003_add_google_cloud_connections
Create Date: 2025-11-20

Adds token tracking columns for OPT-002 Context Window Management:
- tokens_saved: Tracks cumulative tokens saved via summarization and pruning
- context_pruned_count: Counts how many times context was pruned for this conversation
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '004_add_context_metrics'
down_revision: Union[str, None] = '003_add_google_cloud_connections'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add context management tracking columns
    op.add_column(
        'conversations',
        sa.Column('tokens_saved', sa.Integer(), nullable=False, server_default='0')
    )
    op.add_column(
        'conversations',
        sa.Column('context_pruned_count', sa.Integer(), nullable=False, server_default='0')
    )

    # Create index for querying conversations with high token savings
    op.create_index(
        'idx_conversations_tokens_saved',
        'conversations',
        ['tokens_saved'],
        unique=False
    )


def downgrade() -> None:
    # Drop index
    op.drop_index('idx_conversations_tokens_saved', table_name='conversations')

    # Drop columns
    op.drop_column('conversations', 'context_pruned_count')
    op.drop_column('conversations', 'tokens_saved')
