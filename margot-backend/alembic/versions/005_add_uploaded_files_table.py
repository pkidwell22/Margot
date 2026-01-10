"""Add uploaded_files table for file attachments

Revision ID: 005_add_uploaded_files
Revises: 004_add_context_metrics
Create Date: 2025-11-22

Adds table for storing file upload metadata:
- Tracks uploaded files with user/conversation association
- Stores extracted text content for LLM context
- Supports automatic cleanup via expires_at timestamp
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB


# revision identifiers, used by Alembic.
revision: str = '005_add_uploaded_files'
down_revision: Union[str, None] = '004_add_context_metrics'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create uploaded_files table
    op.create_table(
        'uploaded_files',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', sa.String(255), nullable=False),
        sa.Column('conversation_id', UUID(as_uuid=True), sa.ForeignKey('conversations.id', ondelete='CASCADE'), nullable=True),

        # File metadata
        sa.Column('filename', sa.String(500), nullable=False),
        sa.Column('original_filename', sa.String(500), nullable=False),
        sa.Column('mime_type', sa.String(100), nullable=False),
        sa.Column('file_size_bytes', sa.Integer(), nullable=False),

        # Storage
        sa.Column('file_path', sa.Text(), nullable=False),

        # Extracted content
        sa.Column('text_content', sa.Text(), nullable=True),
        sa.Column('preview_text', sa.Text(), nullable=True),
        sa.Column('metadata', JSONB, server_default='{}', nullable=False),

        # State
        sa.Column('processing_status', sa.String(50), server_default='pending', nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),

        # Audit
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=True),
    )

    # Create indexes
    op.create_index('idx_uploaded_files_user', 'uploaded_files', ['user_id'])
    op.create_index('idx_uploaded_files_conversation', 'uploaded_files', ['conversation_id'])
    op.create_index('idx_uploaded_files_expires', 'uploaded_files', ['expires_at'])
    op.create_index('idx_uploaded_files_user_created', 'uploaded_files', ['user_id', 'created_at'])


def downgrade() -> None:
    # Drop indexes
    op.drop_index('idx_uploaded_files_user_created', table_name='uploaded_files')
    op.drop_index('idx_uploaded_files_expires', table_name='uploaded_files')
    op.drop_index('idx_uploaded_files_conversation', table_name='uploaded_files')
    op.drop_index('idx_uploaded_files_user', table_name='uploaded_files')

    # Drop table
    op.drop_table('uploaded_files')
