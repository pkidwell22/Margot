"""Add coding_practices table for RAG system

Revision ID: 006_add_coding_practices
Revises: 005_add_uploaded_files
Create Date: 2025-11-23

Adds table for storing coding best practices and patterns:
- Vector embeddings for semantic search (pgvector)
- Category-based organization
- Language/framework filtering
- Usage tracking and success metrics
- Support for user-specific and global practices
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB


# revision identifiers, used by Alembic.
revision: str = '006_add_coding_practices'
down_revision: Union[str, None] = '005_add_uploaded_files'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create coding_practices table
    op.create_table(
        'coding_practices',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', sa.String(255), nullable=True),  # NULL for global practices

        # Content
        sa.Column('category', sa.String(50), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('embedding', sa.Text(), nullable=True),  # Will be vector(1536)

        # Tech stack
        sa.Column('language', sa.String(50), nullable=True),
        sa.Column('framework', sa.String(50), nullable=True),

        # Quality metrics
        sa.Column('confidence', sa.Float(), server_default='1.0', nullable=False),
        sa.Column('usage_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('success_rate', sa.Float(), server_default='1.0', nullable=False),

        # Metadata
        sa.Column('metadata', JSONB, server_default='{}', nullable=False),

        # Timestamps
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
    )

    # Convert embedding column to vector type
    op.execute('ALTER TABLE coding_practices ALTER COLUMN embedding TYPE vector(1536) USING embedding::vector(1536)')

    # Create HNSW index for fast vector similarity search
    op.execute("""
        CREATE INDEX idx_coding_practices_embedding_hnsw
        ON coding_practices USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)

    # Create composite indexes for filtering
    op.create_index('idx_coding_practices_category', 'coding_practices', ['category', 'user_id'])
    op.create_index('idx_coding_practices_language', 'coding_practices', ['language', 'framework'])
    op.create_index('idx_coding_practices_user', 'coding_practices', ['user_id'])
    op.create_index('idx_coding_practices_confidence', 'coding_practices', ['confidence'])

    # Full-text search index on title + content
    op.execute("""
        CREATE INDEX idx_coding_practices_search
        ON coding_practices USING GIN (to_tsvector('english', title || ' ' || content))
    """)


def downgrade() -> None:
    # Drop indexes
    op.execute('DROP INDEX IF EXISTS idx_coding_practices_search')
    op.execute('DROP INDEX IF EXISTS idx_coding_practices_embedding_hnsw')
    op.drop_index('idx_coding_practices_confidence', table_name='coding_practices')
    op.drop_index('idx_coding_practices_user', table_name='coding_practices')
    op.drop_index('idx_coding_practices_language', table_name='coding_practices')
    op.drop_index('idx_coding_practices_category', table_name='coding_practices')

    # Drop table
    op.drop_table('coding_practices')
