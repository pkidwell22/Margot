"""Initial memory schema with pgvector

Revision ID: 001_initial_memory
Revises:
Create Date: 2025-01-16

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '001_initial_memory'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Enable pgvector extension
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')

    # Create conversations table
    op.create_table(
        'conversations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('title', sa.String(500)),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.create_index('idx_conversations_user_created', 'conversations', ['user_id', 'created_at'])

    # Create messages table
    op.create_table(
        'messages',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('conversation_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('role', sa.String(50), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column('tool_calls', postgresql.JSONB),
        sa.Column('tool_results', postgresql.JSONB),
    )
    op.create_index('idx_messages_conversation', 'messages', ['conversation_id', 'created_at'])

    # Create semantic_memories table
    op.create_table(
        'semantic_memories',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', sa.String(255), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('embedding', sa.Text(), nullable=True),  # Will be vector(1536)
        sa.Column('category', sa.String(100)),
        sa.Column('confidence', sa.Float(), nullable=False, server_default=sa.text('1.0')),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('source_conversation_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('conversations.id')),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )

    # Change embedding column type to vector
    op.execute('ALTER TABLE semantic_memories ALTER COLUMN embedding TYPE vector(1536) USING embedding::vector(1536)')

    op.create_index('idx_semantic_user', 'semantic_memories', ['user_id'])
    op.create_index('idx_semantic_category', 'semantic_memories', ['category'])
    # Create HNSW index for vector similarity search
    op.execute("""
        CREATE INDEX idx_semantic_embedding_hnsw ON semantic_memories
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)

    # Create episodic_memories table
    op.create_table(
        'episodic_memories',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', sa.String(255), nullable=False),
        sa.Column('conversation_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('embedding', sa.Text(), nullable=True),  # Will be vector(1536)
        sa.Column('key_topics', postgresql.ARRAY(sa.Text())),
        sa.Column('importance_score', sa.Float(), nullable=False, server_default=sa.text('0.5')),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )

    # Change embedding column type to vector
    op.execute('ALTER TABLE episodic_memories ALTER COLUMN embedding TYPE vector(1536) USING embedding::vector(1536)')

    op.create_index('idx_episodic_user_created', 'episodic_memories', ['user_id', 'created_at'])
    op.create_index('idx_episodic_importance', 'episodic_memories', ['importance_score'])
    # Create HNSW index for vector similarity search
    op.execute("""
        CREATE INDEX idx_episodic_embedding_hnsw ON episodic_memories
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)

    # Create procedural_memories table
    op.create_table(
        'procedural_memories',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', sa.String(255)),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text()),
        sa.Column('workflow_template', postgresql.JSONB, nullable=False),
        sa.Column('embedding', sa.Text(), nullable=True),  # Will be vector(1536)
        sa.Column('tags', postgresql.ARRAY(sa.Text())),
        sa.Column('usage_count', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('success_rate', sa.Float(), nullable=False, server_default=sa.text('1.0')),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('version', sa.Integer(), nullable=False, server_default=sa.text('1')),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )

    # Change embedding column type to vector
    op.execute('ALTER TABLE procedural_memories ALTER COLUMN embedding TYPE vector(1536) USING embedding::vector(1536)')

    op.create_index('idx_procedural_tags', 'procedural_memories', ['tags'], postgresql_using='gin')
    op.create_index('idx_procedural_user', 'procedural_memories', ['user_id'])
    op.create_index('idx_procedural_name', 'procedural_memories', ['name'])
    # Create HNSW index for vector similarity search
    op.execute("""
        CREATE INDEX idx_procedural_embedding_hnsw ON procedural_memories
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)

    # Create memory_operations table
    op.create_table(
        'memory_operations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('operation_type', sa.String(50)),
        sa.Column('memory_type', sa.String(50)),
        sa.Column('memory_id', postgresql.UUID(as_uuid=True)),
        sa.Column('user_id', sa.String(255)),
        sa.Column('conversation_id', postgresql.UUID(as_uuid=True)),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.create_index('idx_memory_ops_user_created', 'memory_operations', ['user_id', 'created_at'])
    op.create_index('idx_memory_ops_type', 'memory_operations', ['operation_type', 'memory_type'])


def downgrade() -> None:
    op.drop_table('memory_operations')
    op.drop_table('procedural_memories')
    op.drop_table('episodic_memories')
    op.drop_table('semantic_memories')
    op.drop_table('messages')
    op.drop_table('conversations')
    op.execute('DROP EXTENSION IF EXISTS vector')
