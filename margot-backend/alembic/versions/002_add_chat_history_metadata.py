"""Add chat history metadata to conversations table

Revision ID: 002_add_chat_history
Revises: 001_initial_memory
Create Date: 2025-01-17

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '002_add_chat_history'
down_revision: Union[str, None] = '001_initial_memory'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add new columns (title already exists from 001_initial_memory)
    op.add_column('conversations', sa.Column('is_pinned', sa.Boolean(), nullable=False, server_default='false'))
    op.add_column('conversations', sa.Column('last_message_at', sa.TIMESTAMP(), nullable=False, server_default=sa.text('NOW()')))
    op.add_column('conversations', sa.Column('message_count', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('conversations', sa.Column('token_count', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('conversations', sa.Column('preview_text', sa.Text(), nullable=True))

    # Create indexes
    # Index for listing conversations (most common query)
    op.create_index(
        'idx_conversations_user_last_message',
        'conversations',
        ['user_id', sa.text('last_message_at DESC')],
        unique=False
    )

    # Index for pinned conversations at top
    op.create_index(
        'idx_conversations_user_pinned',
        'conversations',
        ['user_id', sa.text('is_pinned DESC'), sa.text('last_message_at DESC')],
        unique=False
    )

    # Create GIN index for full-text search on title
    op.execute(
        "CREATE INDEX idx_conversations_title_search "
        "ON conversations USING gin(to_tsvector('english', COALESCE(title, '')))"
    )

    # Create auto-update function
    op.execute("""
        CREATE OR REPLACE FUNCTION update_conversation_metadata()
        RETURNS TRIGGER AS $$
        BEGIN
            UPDATE conversations
            SET
                last_message_at = NOW(),
                message_count = message_count + 1,
                updated_at = NOW()
            WHERE id = NEW.conversation_id;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    # Create trigger
    op.execute("""
        CREATE TRIGGER message_insert_update_conversation
        AFTER INSERT ON messages
        FOR EACH ROW
        EXECUTE FUNCTION update_conversation_metadata();
    """)

    # Backfill existing data
    # Update last_message_at from most recent message
    op.execute("""
        UPDATE conversations c
        SET last_message_at = COALESCE(
            (
                SELECT MAX(created_at)
                FROM messages m
                WHERE m.conversation_id = c.id
            ),
            c.created_at
        );
    """)

    # Update message_count
    op.execute("""
        UPDATE conversations c
        SET message_count = (
            SELECT COUNT(*)
            FROM messages m
            WHERE m.conversation_id = c.id
        );
    """)

    # Set preview_text from first user message
    op.execute("""
        UPDATE conversations c
        SET preview_text = (
            SELECT LEFT(content, 200)
            FROM messages m
            WHERE m.conversation_id = c.id
              AND m.role = 'user'
            ORDER BY m.created_at ASC
            LIMIT 1
        )
        WHERE preview_text IS NULL;
    """)


def downgrade() -> None:
    # Drop trigger and function
    op.execute("DROP TRIGGER IF EXISTS message_insert_update_conversation ON messages")
    op.execute("DROP FUNCTION IF EXISTS update_conversation_metadata()")

    # Drop indexes
    op.drop_index('idx_conversations_title_search', table_name='conversations')
    op.drop_index('idx_conversations_user_pinned', table_name='conversations')
    op.drop_index('idx_conversations_user_last_message', table_name='conversations')

    # Drop columns
    op.drop_column('conversations', 'preview_text')
    op.drop_column('conversations', 'token_count')
    op.drop_column('conversations', 'message_count')
    op.drop_column('conversations', 'last_message_at')
    op.drop_column('conversations', 'is_pinned')
