"""reconcile_notification_schema_types

Revision ID: 748f13c9d2a1
Revises: 74726afe79e3
Create Date: 2026-02-11 00:10:00

This follow-up migration reconciles notification schema types for databases
that already applied 74726afe79e3 before UUID/JSONB/FK adjustments were made.
It is safe to run against already-correct schemas (no-op checks).
"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "748f13c9d2a1"
down_revision: Union[str, None] = "74726afe79e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto"')

    # device_registrations.id: text -> uuid (if needed)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'device_registrations'
                  AND column_name = 'id'
                  AND data_type = 'text'
            ) THEN
                ALTER TABLE device_registrations
                    ALTER COLUMN id DROP DEFAULT,
                    ALTER COLUMN id TYPE uuid USING NULLIF(id, '')::uuid,
                    ALTER COLUMN id SET DEFAULT gen_random_uuid();
            END IF;
        END
        $$;
        """
    )

    # notification_queue.id: text -> uuid (if needed)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'notification_queue'
                  AND column_name = 'id'
                  AND data_type = 'text'
            ) THEN
                ALTER TABLE notification_queue
                    ALTER COLUMN id DROP DEFAULT,
                    ALTER COLUMN id TYPE uuid USING NULLIF(id, '')::uuid,
                    ALTER COLUMN id SET DEFAULT gen_random_uuid();
            END IF;
        END
        $$;
        """
    )

    # notification_queue.metadata: text -> jsonb (if needed)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'notification_queue'
                  AND column_name = 'metadata'
                  AND data_type = 'text'
            ) THEN
                ALTER TABLE notification_queue
                    ALTER COLUMN metadata DROP DEFAULT,
                    ALTER COLUMN metadata TYPE jsonb
                        USING CASE
                            WHEN metadata IS NULL OR btrim(metadata) = '' THEN '{}'::jsonb
                            ELSE metadata::jsonb
                        END,
                    ALTER COLUMN metadata SET DEFAULT '{}'::jsonb;
            END IF;
        END
        $$;
        """
    )

    # notification_queue.conversation_id: text -> uuid (if needed)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'notification_queue'
                  AND column_name = 'conversation_id'
                  AND data_type = 'text'
            ) THEN
                ALTER TABLE notification_queue
                    ALTER COLUMN conversation_id TYPE uuid
                        USING CASE
                            WHEN conversation_id IS NULL OR btrim(conversation_id) = '' THEN NULL
                            WHEN conversation_id ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
                                THEN conversation_id::uuid
                            ELSE NULL
                        END;
            END IF;
        END
        $$;
        """
    )

    # Ensure FK exists on notification_queue.conversation_id -> conversations.id
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint c
                JOIN pg_class t ON c.conrelid = t.oid
                JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(c.conkey)
                WHERE t.relname = 'notification_queue'
                  AND c.contype = 'f'
                  AND a.attname = 'conversation_id'
            ) THEN
                ALTER TABLE notification_queue
                    ADD CONSTRAINT fk_notification_queue_conversation_id
                    FOREIGN KEY (conversation_id)
                    REFERENCES conversations(id)
                    ON DELETE SET NULL;
            END IF;
        END
        $$;
        """
    )

    # Normalize defaults for consistency.
    op.execute(
        "ALTER TABLE device_registrations ALTER COLUMN platform SET DEFAULT 'ios'"
    )
    op.execute(
        "ALTER TABLE device_registrations ALTER COLUMN is_active SET DEFAULT true"
    )
    op.execute(
        "ALTER TABLE notification_queue ALTER COLUMN category SET DEFAULT 'message'"
    )
    op.execute(
        "ALTER TABLE notification_queue ALTER COLUMN priority SET DEFAULT 'normal'"
    )
    op.execute(
        "ALTER TABLE notification_queue ALTER COLUMN status SET DEFAULT 'pending'"
    )


def downgrade() -> None:
    # Drop FK(s) on notification_queue.conversation_id, regardless of name.
    op.execute(
        """
        DO $$
        DECLARE
            fk_name text;
        BEGIN
            FOR fk_name IN
                SELECT c.conname
                FROM pg_constraint c
                JOIN pg_class t ON c.conrelid = t.oid
                JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(c.conkey)
                WHERE t.relname = 'notification_queue'
                  AND c.contype = 'f'
                  AND a.attname = 'conversation_id'
            LOOP
                EXECUTE format('ALTER TABLE notification_queue DROP CONSTRAINT %I', fk_name);
            END LOOP;
        END
        $$;
        """
    )

    # notification_queue.conversation_id: uuid -> text (if needed)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'notification_queue'
                  AND column_name = 'conversation_id'
                  AND data_type = 'uuid'
            ) THEN
                ALTER TABLE notification_queue
                    ALTER COLUMN conversation_id TYPE text USING conversation_id::text;
            END IF;
        END
        $$;
        """
    )

    # notification_queue.metadata: jsonb -> text (if needed)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'notification_queue'
                  AND column_name = 'metadata'
                  AND data_type = 'jsonb'
            ) THEN
                ALTER TABLE notification_queue
                    ALTER COLUMN metadata DROP DEFAULT,
                    ALTER COLUMN metadata TYPE text USING metadata::text,
                    ALTER COLUMN metadata SET DEFAULT '{}';
            END IF;
        END
        $$;
        """
    )

    # notification_queue.id: uuid -> text (if needed)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'notification_queue'
                  AND column_name = 'id'
                  AND data_type = 'uuid'
            ) THEN
                ALTER TABLE notification_queue
                    ALTER COLUMN id DROP DEFAULT,
                    ALTER COLUMN id TYPE text USING id::text,
                    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text;
            END IF;
        END
        $$;
        """
    )

    # device_registrations.id: uuid -> text (if needed)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'device_registrations'
                  AND column_name = 'id'
                  AND data_type = 'uuid'
            ) THEN
                ALTER TABLE device_registrations
                    ALTER COLUMN id DROP DEFAULT,
                    ALTER COLUMN id TYPE text USING id::text,
                    ALTER COLUMN id SET DEFAULT gen_random_uuid()::text;
            END IF;
        END
        $$;
        """
    )
