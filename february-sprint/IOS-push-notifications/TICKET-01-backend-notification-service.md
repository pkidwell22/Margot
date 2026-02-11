# TICKET-01: Backend Notification Service + Database Queue

**Priority**: High (Foundation for all other tickets)
**Effort**: 45 minutes
**Risk**: Low (new tables, no existing code modified)
**Status**: Ready for Implementation

---

## Overview

Create a notification service that persists notification messages to PostgreSQL and provides APIs for queuing, retrieving, and acknowledging notifications. This replaces the in-memory device registry in `devices.py` with proper database-backed storage.

---

## Database Schema

### New Tables

```sql
-- Device registration (replaces in-memory _device_registry)
CREATE TABLE IF NOT EXISTS device_registrations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    device_token VARCHAR(512) NOT NULL,
    platform VARCHAR(50) NOT NULL DEFAULT 'ios',
    app_version VARCHAR(50),
    registered_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    last_seen TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    is_active BOOLEAN DEFAULT TRUE,
    UNIQUE(user_id, device_token)
);

CREATE INDEX idx_device_reg_user ON device_registrations(user_id) WHERE is_active = TRUE;

-- Notification queue
CREATE TABLE IF NOT EXISTS notification_queue (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    title VARCHAR(500) NOT NULL,
    body TEXT NOT NULL,
    category VARCHAR(100) DEFAULT 'margot_message',
    priority VARCHAR(20) DEFAULT 'normal',  -- 'low', 'normal', 'high', 'critical'
    metadata JSONB DEFAULT '{}',
    conversation_id VARCHAR(255),  -- optional: link to existing conversation
    status VARCHAR(50) DEFAULT 'pending',  -- 'pending', 'delivered', 'read', 'expired'
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    delivered_at TIMESTAMP WITH TIME ZONE,
    read_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE DEFAULT (NOW() + INTERVAL '24 hours')
);

CREATE INDEX idx_notif_queue_user_pending ON notification_queue(user_id, status) 
    WHERE status = 'pending';
CREATE INDEX idx_notif_queue_created ON notification_queue(created_at DESC);
```

### Alembic Migration

**File**: `margot-backend/alembic/versions/011_add_notification_tables.py`

Follows the repo's existing Alembic pattern (see `005_add_uploaded_files_table.py` for reference).

```python
"""Add notification tables for iOS push notifications

Revision ID: 011_add_notification_tables
Revises: 010_update_conversation_preview_trigger
Create Date: 2026-02-XX

Adds device_registrations and notification_queue tables for the
iOS push notification pipeline.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB


revision: str = '011_add_notification_tables'
down_revision: Union[str, None] = '010_update_conversation_preview_trigger'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Device registration (replaces in-memory _device_registry)
    op.create_table(
        'device_registrations',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', sa.String(255), nullable=False),
        sa.Column('device_token', sa.String(512), nullable=False),
        sa.Column('platform', sa.String(50), nullable=False, server_default='ios'),
        sa.Column('app_version', sa.String(50), nullable=True),
        sa.Column('registered_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('last_seen', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('is_active', sa.Boolean(), server_default='true'),
        sa.UniqueConstraint('user_id', 'device_token', name='uq_device_user_token'),
    )
    op.create_index(
        'idx_device_reg_user', 'device_registrations', ['user_id'],
        postgresql_where=sa.text('is_active = TRUE')
    )

    # Notification queue
    op.create_table(
        'notification_queue',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', sa.String(255), nullable=False),
        sa.Column('title', sa.String(500), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('category', sa.String(100), server_default='margot_message'),
        sa.Column('priority', sa.String(20), server_default='normal'),
        sa.Column('metadata', JSONB(), server_default='{}'),
        sa.Column('conversation_id', sa.String(255), nullable=True),
        sa.Column('status', sa.String(50), server_default='pending'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), server_default=sa.text("NOW() + INTERVAL '24 hours'")),
    )
    op.create_index(
        'idx_notif_queue_user_pending', 'notification_queue', ['user_id', 'status'],
        postgresql_where=sa.text("status = 'pending'")
    )
    op.create_index('idx_notif_queue_created', 'notification_queue', ['created_at'])


def downgrade() -> None:
    op.drop_index('idx_notif_queue_created', table_name='notification_queue')
    op.drop_index('idx_notif_queue_user_pending', table_name='notification_queue')
    op.drop_table('notification_queue')
    op.drop_index('idx_device_reg_user', table_name='device_registrations')
    op.drop_table('device_registrations')
```

---

## Notification Service

**File**: `margot-backend/app/services/notification_service.py`

```python
"""Notification service for managing push notifications to iOS devices."""
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import text
from app.database import get_db_session

logger = logging.getLogger(__name__)

# Active WebSocket connections: user_id -> set of WebSocket objects
_active_connections: dict[str, set] = {}


class NotificationService:
    """Manages notification queuing, delivery, and WebSocket broadcasting."""

    # ── Queue Operations ──────────────────────────────────────────

    async def queue_notification(
        self,
        user_id: str,
        title: str,
        body: str,
        category: str = "margot_message",
        priority: str = "normal",
        metadata: dict | None = None,
        conversation_id: str | None = None,
    ) -> str:
        """
        Queue a notification for delivery.
        
        Returns the notification ID.
        Attempts immediate WebSocket delivery if client is connected.
        """
        notification_id = str(uuid.uuid4())
        
        async with get_db_session() as db:
            await db.execute(
                text("""
                    INSERT INTO notification_queue 
                        (id, user_id, title, body, category, priority, metadata, conversation_id)
                    VALUES 
                        (:id, :user_id, :title, :body, :category, :priority, CAST(:metadata AS jsonb), :conversation_id)
                """),
                {
                    "id": notification_id,
                    "user_id": user_id,
                    "title": title,
                    "body": body,
                    "category": category,
                    "priority": priority,
                    "metadata": json.dumps(metadata or {}),
                    "conversation_id": conversation_id,
                },
            )
            await db.commit()

        logger.info(f"[NOTIFY] Queued notification {notification_id[:8]} for user {user_id}: {title}")

        # Attempt immediate WebSocket delivery
        delivered = await self.broadcast_to_user(user_id, {
            "type": "notification",
            "id": notification_id,
            "title": title,
            "body": body,
            "category": category,
            "priority": priority,
            "metadata": metadata or {},
            "conversation_id": conversation_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })

        if delivered:
            await self.mark_delivered(notification_id)
            logger.info(f"[NOTIFY] Delivered {notification_id[:8]} via WebSocket")
        else:
            logger.info(f"[NOTIFY] {notification_id[:8]} queued (no active WebSocket)")

        return notification_id

    async def get_pending_notifications(self, user_id: str) -> list[dict]:
        """Get all pending (undelivered) notifications for a user."""
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT id, title, body, category, priority, metadata, 
                           conversation_id, created_at
                    FROM notification_queue
                    WHERE user_id = :user_id 
                      AND status = 'pending'
                      AND (expires_at IS NULL OR expires_at > NOW())
                    ORDER BY created_at ASC
                """),
                {"user_id": user_id},
            )
            rows = result.fetchall()

        return [
            {
                "id": str(row.id),
                "title": row.title,
                "body": row.body,
                "category": row.category,
                "priority": row.priority,
                "metadata": row.metadata or {},
                "conversation_id": row.conversation_id,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]

    async def mark_delivered(self, notification_id: str) -> None:
        """Mark a notification as delivered."""
        async with get_db_session() as db:
            await db.execute(
                text("""
                    UPDATE notification_queue 
                    SET status = 'delivered', delivered_at = NOW()
                    WHERE id = :id
                """),
                {"id": notification_id},
            )
            await db.commit()

    async def mark_read(self, notification_id: str) -> None:
        """Mark a notification as read."""
        async with get_db_session() as db:
            await db.execute(
                text("""
                    UPDATE notification_queue 
                    SET status = 'read', read_at = NOW()
                    WHERE id = :id
                """),
                {"id": notification_id},
            )
            await db.commit()

    async def mark_batch_delivered(self, notification_ids: list[str]) -> None:
        """Mark multiple notifications as delivered (used after WebSocket flush)."""
        if not notification_ids:
            return
        async with get_db_session() as db:
            await db.execute(
                text("""
                    UPDATE notification_queue 
                    SET status = 'delivered', delivered_at = NOW()
                    WHERE id = ANY(CAST(:ids AS uuid[]))
                """),
                {"ids": notification_ids},
            )
            await db.commit()

    # ── WebSocket Connection Management ───────────────────────────

    def register_connection(self, user_id: str, websocket) -> None:
        """Register a WebSocket connection for a user."""
        if user_id not in _active_connections:
            _active_connections[user_id] = set()
        _active_connections[user_id].add(websocket)
        logger.info(f"[NOTIFY] WebSocket connected for user {user_id} ({len(_active_connections[user_id])} active)")

    def unregister_connection(self, user_id: str, websocket) -> None:
        """Unregister a WebSocket connection."""
        if user_id in _active_connections:
            _active_connections[user_id].discard(websocket)
            if not _active_connections[user_id]:
                del _active_connections[user_id]
            logger.info(f"[NOTIFY] WebSocket disconnected for user {user_id}")

    def has_active_connection(self, user_id: str) -> bool:
        """Check if user has any active WebSocket connections."""
        return user_id in _active_connections and len(_active_connections[user_id]) > 0

    async def broadcast_to_user(self, user_id: str, message: dict) -> bool:
        """
        Send a message to all active WebSocket connections for a user.
        Returns True if at least one connection received the message.
        """
        if not self.has_active_connection(user_id):
            return False

        import json
        payload = json.dumps(message)
        dead_connections = set()
        delivered = False

        for ws in _active_connections.get(user_id, set()):
            try:
                await ws.send_text(payload)
                delivered = True
            except Exception as e:
                logger.warning(f"[NOTIFY] WebSocket send failed: {e}")
                dead_connections.add(ws)

        # Clean up dead connections
        for ws in dead_connections:
            self.unregister_connection(user_id, ws)

        return delivered

    # ── Device Registration (DB-backed) ───────────────────────────

    async def register_device(
        self,
        user_id: str,
        device_token: str,
        platform: str = "ios",
        app_version: str | None = None,
    ) -> str:
        """Register or update a device for notifications."""
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    INSERT INTO device_registrations (user_id, device_token, platform, app_version)
                    VALUES (:user_id, :device_token, :platform, :app_version)
                    ON CONFLICT (user_id, device_token) DO UPDATE SET
                        last_seen = NOW(),
                        is_active = TRUE,
                        app_version = COALESCE(:app_version, device_registrations.app_version)
                    RETURNING id
                """),
                {
                    "user_id": user_id,
                    "device_token": device_token,
                    "platform": platform,
                    "app_version": app_version,
                },
            )
            await db.commit()
            row = result.fetchone()
            return str(row.id)


# Singleton
_notification_service: NotificationService | None = None


def get_notification_service() -> NotificationService:
    global _notification_service
    if _notification_service is None:
        _notification_service = NotificationService()
    return _notification_service
```

### Supplementary Clarifications (Common Misreads)

- Add `op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")` near the top of the migration `upgrade()` before tables using `gen_random_uuid()`.
- Queue state semantics for v1 are intentionally simple: `pending -> delivered -> read`; `ack` should be idempotent (safe to call even if already delivered).
- `mark_batch_delivered` may run on connect flush and then again via client `ack`; duplicate updates are expected and harmless.

---

## Update devices.py Router

Replace the in-memory implementation with the DB-backed service. Keep the same API surface.

**File**: `margot-backend/app/routers/devices.py`

Key changes:
- Import `get_notification_service` from the new service
- Replace `_device_registry` dict operations with service method calls
- Add endpoints for pending notifications and acknowledgment:
  - `GET /api/devices/notifications/pending/{user_id}` — fetch undelivered notifications
  - `POST /api/devices/notifications/{notification_id}/delivered` — mark as delivered
  - `POST /api/devices/notifications/{notification_id}/read` — mark as read

---

## Testing

```bash
# 1. Run migration
cd margot-backend && alembic upgrade head

# 2. Test device registration
curl -X POST http://localhost:8000/api/devices/register \
  -H "Content-Type: application/json" \
  -d '{"device_token": "test_token_123", "user_id": "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e", "platform": "ios"}'

# 3. Test notification queuing (via Python)
# In a test script or iPython:
from app.services.notification_service import get_notification_service
svc = get_notification_service()
await svc.queue_notification(
    user_id="c1d707fd-3cee-4ad4-a20d-3ba4eda2258e",
    title="Hey Patrick",
    body="Just wanted to remind you about the Gate Depot audit.",
    priority="normal"
)

# 4. Verify pending notifications
curl http://localhost:8000/api/devices/notifications/pending/c1d707fd-3cee-4ad4-a20d-3ba4eda2258e
```

---

## Success Criteria

- [ ] Migration runs cleanly on existing PostgreSQL
- [ ] Device registration persists across backend restarts
- [ ] Notifications queue correctly with all fields
- [ ] Pending notifications endpoint returns correct results
- [ ] Delivered/read status updates work
- [ ] WebSocket connection registry tracks active connections
- [ ] Broadcast sends to all active connections for a user

---

## Rollback

- Downgrade migration: `cd margot-backend && alembic downgrade 010_update_conversation_preview_trigger`
- Revert `devices.py` to previous in-memory version (git checkout)
- No other files affected
