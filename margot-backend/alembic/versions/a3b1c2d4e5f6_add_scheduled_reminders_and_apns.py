"""add_scheduled_reminders_and_apns

Revision ID: a3b1c2d4e5f6
Revises: 748f13c9d2a1
Create Date: 2026-02-11 12:00:00.000000

Phase 1 of Scheduled Reminders + APNs sprint.
Creates: scheduled_reminders, notification_events, device_push_tokens,
         notification_delivery_attempts.
"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "a3b1c2d4e5f6"
down_revision: Union[str, None] = "748f13c9d2a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Guard: ensure pgcrypto is available for gen_random_uuid()
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto"')

    # ── Table 1: scheduled_reminders ──
    op.execute("""
        CREATE TABLE scheduled_reminders (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id         VARCHAR(255) NOT NULL,
            conversation_id UUID NULL,
            title           VARCHAR(255) NOT NULL,
            body            TEXT NOT NULL,
            due_at          TIMESTAMPTZ NOT NULL,
            priority        VARCHAR(16) NOT NULL DEFAULT 'normal',
            status          VARCHAR(32) NOT NULL DEFAULT 'scheduled',
            idempotency_key VARCHAR(255) NOT NULL,
            attempt_count   INT NOT NULL DEFAULT 0,
            max_attempts    INT NOT NULL DEFAULT 5,
            next_attempt_at TIMESTAMPTZ NULL,
            lock_owner      VARCHAR(128) NULL,
            lock_expires_at TIMESTAMPTZ NULL,
            last_error      TEXT NULL,
            metadata        JSONB NOT NULL DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            completed_at    TIMESTAMPTZ NULL,
            cancelled_at    TIMESTAMPTZ NULL,

            UNIQUE (user_id, idempotency_key)
        )
    """)

    # Partial index: due-scan query for scheduled + retry_wait
    op.execute("""
        CREATE INDEX ix_scheduled_reminders_due_scan
            ON scheduled_reminders (status, due_at)
            WHERE status IN ('scheduled', 'retry_wait')
    """)

    # Partial index: retry_wait next_attempt_at scan
    op.execute("""
        CREATE INDEX ix_scheduled_reminders_retry_scan
            ON scheduled_reminders (status, next_attempt_at)
            WHERE status = 'retry_wait'
    """)

    # Index: expired lease recovery
    op.execute("""
        CREATE INDEX ix_scheduled_reminders_lock_expires
            ON scheduled_reminders (lock_expires_at)
            WHERE lock_expires_at IS NOT NULL
    """)

    # ── Table 2: notification_events ──
    op.execute("""
        CREATE TABLE notification_events (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id         VARCHAR(255) NOT NULL,
            reminder_id     UUID NULL REFERENCES scheduled_reminders(id) ON DELETE SET NULL,
            conversation_id UUID NULL,
            event_type      VARCHAR(64) NOT NULL,
            title           VARCHAR(255) NOT NULL,
            body            TEXT NOT NULL,
            payload         JSONB NOT NULL DEFAULT '{}',
            dedupe_key      VARCHAR(255) NOT NULL UNIQUE,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)

    op.execute("""
        CREATE INDEX ix_notification_events_user
            ON notification_events (user_id, created_at DESC)
    """)

    # ── Table 3: device_push_tokens ──
    op.execute("""
        CREATE TABLE device_push_tokens (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id         VARCHAR(255) NOT NULL,
            platform        VARCHAR(16) NOT NULL DEFAULT 'ios',
            apns_environment VARCHAR(16) NOT NULL,
            bundle_id       VARCHAR(255) NOT NULL,
            token_hash      VARCHAR(128) NOT NULL,
            token_encrypted TEXT NOT NULL,
            is_active       BOOLEAN NOT NULL DEFAULT TRUE,
            last_seen_at    TIMESTAMPTZ NULL,
            invalidated_at  TIMESTAMPTZ NULL,
            invalid_reason  TEXT NULL,
            app_version     VARCHAR(32) NULL,
            device_model    VARCHAR(64) NULL,
            os_version      VARCHAR(32) NULL,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

            UNIQUE (user_id, token_hash)
        )
    """)

    # Partial index: active tokens by user
    op.execute("""
        CREATE INDEX ix_device_push_tokens_active
            ON device_push_tokens (user_id)
            WHERE is_active = TRUE
    """)

    # ── Table 4: notification_delivery_attempts ──
    op.execute("""
        CREATE TABLE notification_delivery_attempts (
            id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            event_id             UUID NOT NULL REFERENCES notification_events(id) ON DELETE CASCADE,
            channel              VARCHAR(16) NOT NULL,
            device_token_id      UUID NULL REFERENCES device_push_tokens(id) ON DELETE SET NULL,
            attempt_no           INT NOT NULL DEFAULT 1,
            status               VARCHAR(32) NOT NULL DEFAULT 'pending',
            provider_status_code INT NULL,
            provider_response    JSONB NULL,
            error_code           VARCHAR(64) NULL,
            error_message        TEXT NULL,
            next_retry_at        TIMESTAMPTZ NULL,
            acked_at             TIMESTAMPTZ NULL,
            read_at              TIMESTAMPTZ NULL,
            created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)

    # Unique expression index: one attempt per (event, channel, attempt_no, device)
    op.execute("""
        CREATE UNIQUE INDEX ix_delivery_attempts_unique
            ON notification_delivery_attempts (
                event_id, channel, attempt_no,
                COALESCE(device_token_id::text, '00000000-0000-0000-0000-000000000000')
            )
    """)

    op.execute("""
        CREATE INDEX ix_delivery_attempts_channel_status
            ON notification_delivery_attempts (channel, status, next_retry_at)
    """)

    op.execute("""
        CREATE INDEX ix_delivery_attempts_event
            ON notification_delivery_attempts (event_id, channel)
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS notification_delivery_attempts CASCADE")
    op.execute("DROP TABLE IF EXISTS device_push_tokens CASCADE")
    op.execute("DROP TABLE IF EXISTS notification_events CASCADE")
    op.execute("DROP TABLE IF EXISTS scheduled_reminders CASCADE")
