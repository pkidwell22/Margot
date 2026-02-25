"""Filter [BROWSER CONTROL ...] prefix from preview_text.

Revision ID: 012_filter_bc_preview
Revises: 011_preview_first_user
Create Date: 2026-02-25

Changes:
- Adds regexp_replace to strip [BROWSER CONTROL ...] tags from preview_text
- Applies to both the trigger function and backfill
"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "012_filter_bc_preview"
down_revision: Union[str, None] = "011_preview_first_user"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Shared sanitization SQL: strip code blocks, html tags, [BROWSER CONTROL ...], then collapse whitespace
# Applied inside-out: 1) code blocks, 2) html tags, 3) [BROWSER CONTROL...], 4) whitespace
SANITIZE_SQL = """
NULLIF(
    LEFT(
        BTRIM(
            regexp_replace(
                regexp_replace(
                    regexp_replace(
                        regexp_replace(COALESCE({src}, ''), '```(.|\\n)*?```', ' ', 'g'),
                        '<[^>]+>',
                        ' ',
                        'g'
                    ),
                    '\\[BROWSER CONTROL[^]]*\\]\\s*',
                    '',
                    'gi'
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
"""


def upgrade() -> None:
    sanitize_new = SANITIZE_SQL.format(src="NEW.content")
    sanitize_msg = SANITIZE_SQL.format(src="m.content")

    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION update_conversation_metadata()
        RETURNS TRIGGER AS $$
        DECLARE
            current_preview TEXT;
        BEGIN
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
                        {sanitize_new}
                    ELSE current_preview
                END
            WHERE id = NEW.conversation_id;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    # Backfill all existing conversations
    op.execute(
        f"""
        UPDATE conversations c
        SET preview_text = (
            SELECT {sanitize_msg}
            FROM messages m
            WHERE m.conversation_id = c.id
              AND m.role = 'user'
            ORDER BY m.created_at ASC, m.id ASC
            LIMIT 1
        )
        """
    )


def downgrade() -> None:
    # Restore 011 behavior (no browser control filtering)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION update_conversation_metadata()
        RETURNS TRIGGER AS $$
        DECLARE
            current_preview TEXT;
        BEGIN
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

    # Backfill without browser control filtering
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
