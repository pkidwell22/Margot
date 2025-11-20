"""Add google_cloud_connections table for multi-connection support

Revision ID: 003_google_cloud_connections
Revises: 002_add_chat_history
Create Date: 2025-11-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '003_google_cloud_connections'
down_revision: Union[str, None] = '002_add_chat_history'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create google_cloud_connections table
    op.create_table(
        'google_cloud_connections',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', sa.String(255), nullable=False),

        # Connection metadata
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('description', sa.Text()),
        sa.Column('connection_type', sa.String(50), nullable=False),

        # OAuth credentials (encrypted)
        sa.Column('refresh_token', sa.Text(), nullable=False),
        sa.Column('access_token', sa.Text()),
        sa.Column('token_expiry', sa.DateTime()),

        # Google account info
        sa.Column('google_email', sa.String(255), nullable=False),
        sa.Column('google_user_id', sa.String(100)),

        # Scopes and permissions
        sa.Column('scopes', postgresql.ARRAY(sa.Text()), nullable=False),

        # Connection state
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('TRUE')),
        sa.Column('is_default', sa.Boolean(), nullable=False, server_default=sa.text('FALSE')),
        sa.Column('last_used_at', sa.DateTime()),

        # Audit
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('NOW()')),
    )

    # Create indexes
    op.create_index('idx_gc_connections_user_id', 'google_cloud_connections', ['user_id'])

    # Partial indexes (using raw SQL for WHERE clauses)
    op.execute("""
        CREATE INDEX idx_gc_connections_user_default
        ON google_cloud_connections(user_id, is_default)
        WHERE is_default = TRUE
    """)

    op.execute("""
        CREATE INDEX idx_gc_connections_active
        ON google_cloud_connections(user_id, is_active)
        WHERE is_active = TRUE
    """)

    # Create unique constraints
    op.create_unique_constraint(
        'uq_gc_connections_user_name',
        'google_cloud_connections',
        ['user_id', 'name']
    )
    op.create_unique_constraint(
        'uq_gc_connections_user_email',
        'google_cloud_connections',
        ['user_id', 'google_email']
    )

    # Ensure only one default per user (partial unique index)
    op.execute("""
        CREATE UNIQUE INDEX uq_gc_connections_user_one_default
        ON google_cloud_connections(user_id)
        WHERE is_default = TRUE
    """)

    # Create CHECK constraint for non-empty name
    op.create_check_constraint(
        'ck_gc_connections_name_not_empty',
        'google_cloud_connections',
        sa.text("name != ''")
    )


def downgrade() -> None:
    op.drop_table('google_cloud_connections')
