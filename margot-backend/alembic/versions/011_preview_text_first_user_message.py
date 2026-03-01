"""Change preview_text to use first user message instead of latest message.

Revision ID: 011_preview_first_user
Revises: e0591d33588b
Create Date: 2026-02-25

Changes:
- update_conversation_metadata() now sets preview_text only from the FIRST user message
- preview_text is only set when it is currently NULL (i.e. on the first user message)
- backfills existing conversations using earliest user message
"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "011_preview_first_user"
down_revision: Union[str, None] = "e0591d33588b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Replace trigger function: only set preview_text on the first user message
    op.execute(
        """
        CREATE OR REPLACE FUNCTION update_conversation_metadata()
        RETURNS TRIGGER AS $$
        DECLARE
            current_preview TEXT;
        BEGIN
            -- Get current preview_text
            SELECT preview_text INTO current_preview
            FROM conversations
            WHERE id = NEW.conversation_id;

            UPDATE conversations
            SET
                last_message_at = COALESCE(NEW.created_at, NOW()),
                message_count = message_count + 1,
                updated_at = NOW(),
                preview_text = CASE
                    WHEN current_preview IS NULL AND NEW.role = 'user' THEN
                        NULLIF(
                            LEFT(
                                BTRIM(
                                    regexp_replace(
                                        regexp_replace(
                                            regexp_replace(COALESCE(NEW.content, ''), '```(.|\\n)*?```', ' ', 'g'),
                                            '<[^>]+>',
                                            ' ',
                                            'g'
                                        ),
                                        '[[:space:]]+',
                                        ' ',
                                        'g'
                                    )
                                ),
                                150
                            ),
                            ''
                        )
                    ELSE current_preview
                END
            WHERE id = NEW.conversation_id;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    # Backfill: set preview_text to the first user message for all conversations
    op.execute(
        """
        UPDATE conversations c
        SET preview_text = (
            SELECT NULLIF(
                LEFT(
                    BTRIM(
                        regexp_replace(
                            regexp_replace(
                                regexp_replace(COALESCE(m.content, ''), '```(.|\\n)*?```', ' ', 'g'),
                                '<[^>]+>',
                                ' ',
                                'g'
                            ),
                            '[[:space:]]+',
                            ' ',
                            'g'
                        )
                    ),
                    150
                ),
                ''
            )
            FROM messages m
            WHERE m.conversation_id = c.id
              AND m.role = 'user'
            ORDER BY m.created_at ASC, m.id ASC
            LIMIT 1
        )
        """
    )


def downgrade() -> None:
    # Restore previous behavior: latest user/assistant message
    op.execute(
        """
        CREATE OR REPLACE FUNCTION update_conversation_metadata()
        RETURNS TRIGGER AS $$
        BEGIN
            UPDATE conversations
            SET
                last_message_at = COALESCE(NEW.created_at, NOW()),
                message_count = message_count + 1,
                updated_at = NOW(),
                preview_text = CASE
                    WHEN NEW.role IN ('user', 'assistant') THEN
                        NULLIF(
                            LEFT(
                                BTRIM(
                                    regexp_replace(
                                        regexp_replace(
                                            regexp_replace(COALESCE(NEW.content, ''), '```(.|\\n)*?```', ' ', 'g'),
                                            '<[^>]+>',
                                            ' ',
                                            'g'
                                        ),
                                        '[[:space:]]+',
                                        ' ',
                                        'g'
                                    )
                                ),
                                150
                            ),
                            ''
                        )
                    ELSE preview_text
                END
            WHERE id = NEW.conversation_id;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    # Backfill with latest user/assistant message
    op.execute(
        """
        UPDATE conversations c
        SET preview_text = (
            SELECT NULLIF(
                LEFT(
                    BTRIM(
                        regexp_replace(
                            regexp_replace(
                                regexp_replace(COALESCE(m.content, ''), '```(.|\\n)*?```', ' ', 'g'),
                                '<[^>]+>',
                                ' ',
                                'g'
                            ),
                            '[[:space:]]+',
                            ' ',
                            'g'
                        )
                    ),
                    150
                ),
                ''
            )
            FROM messages m
            WHERE m.conversation_id = c.id
              AND m.role IN ('user', 'assistant')
            ORDER BY m.created_at DESC, m.id DESC
            LIMIT 1
        )
        """
    )
