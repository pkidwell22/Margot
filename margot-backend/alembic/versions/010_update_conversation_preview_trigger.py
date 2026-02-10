"""Update conversation metadata trigger to maintain preview_text.

Revision ID: 010_conv_preview_trigger
Revises: 009_conv_pin_order_indexes
Create Date: 2026-02-09

Changes:
- update_conversation_metadata() now updates preview_text from latest user/assistant message
- preview text is sanitized (code blocks, html tags, whitespace collapse)
- backfills existing conversations using latest user/assistant message
"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "010_conv_preview_trigger"
down_revision: Union[str, None] = "009_conv_pin_order_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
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

    # Backfill preview text with the latest user/assistant message.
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


def downgrade() -> None:
    op.execute(
        """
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
        """
    )

    # Restore legacy preview behavior (first user message, max 200 chars).
    op.execute(
        """
        UPDATE conversations c
        SET preview_text = (
            SELECT LEFT(m.content, 200)
            FROM messages m
            WHERE m.conversation_id = c.id
              AND m.role = 'user'
            ORDER BY m.created_at ASC, m.id ASC
            LIMIT 1
        )
        """
    )
