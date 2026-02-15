"""Notification service for queuing, delivering, and tracking push notifications."""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket
from sqlalchemy import text

from app.database import get_db_session

logger = logging.getLogger(__name__)


class NotificationService:
    """Singleton service for managing notifications and WebSocket connections."""

    _instance: Optional["NotificationService"] = None

    def __init__(self):
        # In-memory WebSocket connection registry: user_id -> set of WebSocket connections
        self._connections: Dict[str, Set[WebSocket]] = {}

    @staticmethod
    def _as_uuid(value: Optional[str]) -> Optional[uuid.UUID]:
        if not value:
            return None
        return uuid.UUID(value)

    @classmethod
    def get_instance(cls) -> "NotificationService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ── WebSocket Connection Registry ──

    def register_connection(self, user_id: str, websocket: WebSocket) -> None:
        if user_id not in self._connections:
            self._connections[user_id] = set()
        self._connections[user_id].add(websocket)
        logger.info(
            f"[NOTIFY] Registered WebSocket for user {user_id} (total: {len(self._connections[user_id])})"
        )

    def unregister_connection(self, user_id: str, websocket: WebSocket) -> None:
        if user_id in self._connections:
            self._connections[user_id].discard(websocket)
            if not self._connections[user_id]:
                del self._connections[user_id]
            logger.info(f"[NOTIFY] Unregistered WebSocket for user {user_id}")

    def has_active_connection(self, user_id: str) -> bool:
        return bool(self._connections.get(user_id))

    async def broadcast_to_user(self, user_id: str, message_dict: dict) -> int:
        """Send JSON message to all active WebSocket connections for a user.
        Returns the number of connections successfully sent to."""
        connections = self._connections.get(user_id, set()).copy()
        sent = 0
        failed = []

        for ws in connections:
            try:
                await ws.send_json(message_dict)
                sent += 1
            except Exception as e:
                logger.warning(f"[NOTIFY] Failed to send to WebSocket: {e}")
                failed.append(ws)

        # Clean up failed connections
        for ws in failed:
            self.unregister_connection(user_id, ws)

        return sent

    # ── Device Registration (DB-backed) ──
    # Legacy: writes to device_registrations (WS tracking).
    # APNs tokens use device_push_tokens (see routers/devices.py).

    async def register_device(
        self,
        user_id: str,
        device_token: str,
        platform: str = "ios",
        app_version: Optional[str] = None,
    ) -> str:
        """Upsert device registration. Returns device ID."""
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    INSERT INTO device_registrations (user_id, device_token, platform, app_version, last_seen, is_active)
                    VALUES (:user_id, :device_token, :platform, :app_version, now(), true)
                    ON CONFLICT ON CONSTRAINT uq_device_user_token
                    DO UPDATE SET last_seen = now(), app_version = :app_version, is_active = true
                    RETURNING id
                """),
                {
                    "user_id": user_id,
                    "device_token": device_token,
                    "platform": platform,
                    "app_version": app_version,
                },
            )
            row = result.fetchone()
            if row is None:
                raise RuntimeError("Failed to upsert device registration")
            device_id = str(row[0])
            logger.info(f"[NOTIFY] Registered device {device_id} for user {user_id}")
            return device_id

    async def unregister_device(
        self, device_token: str, user_id: Optional[str] = None
    ) -> int:
        """Deactivate device by token.

        If user_id is provided, deactivation is scoped to that user.
        Returns count of deactivated devices.
        """
        async with get_db_session() as db:
            if user_id:
                result = await db.execute(
                    text(
                        """
                        UPDATE device_registrations
                        SET is_active = false
                        WHERE device_token = :token
                          AND user_id = :user_id
                        """
                    ),
                    {"token": device_token, "user_id": user_id},
                )
            else:
                result = await db.execute(
                    text(
                        "UPDATE device_registrations SET is_active = false WHERE device_token = :token"
                    ),
                    {"token": device_token},
                )
            count = int(getattr(result, "rowcount", 0) or 0)
            logger.info(
                f"[NOTIFY] Deactivated {count} device(s) with token {device_token[:20]}..."
            )
            return count

    async def get_user_devices(self, user_id: str) -> List[Dict[str, Any]]:
        """Get all active devices for a user."""
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT id, device_token, platform, app_version, last_seen, created_at
                    FROM device_registrations
                    WHERE user_id = :user_id AND is_active = true
                    ORDER BY last_seen DESC
                """),
                {"user_id": user_id},
            )
            return [
                {
                    "device_id": str(row[0]),
                    "device_token": row[1],
                    "platform": row[2],
                    "app_version": row[3],
                    "last_seen": row[4].isoformat() if row[4] else None,
                    "created_at": row[5].isoformat() if row[5] else None,
                }
                for row in result.fetchall()
            ]

    # ── Notification Queue ──

    async def queue_notification(
        self,
        user_id: str,
        title: str,
        body: str,
        priority: str = "normal",
        conversation_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> str:
        """Queue a notification and attempt immediate WebSocket delivery.
        Returns the notification ID."""
        meta_json = json.dumps(metadata or {})

        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    INSERT INTO notification_queue
                        (user_id, title, body, priority, conversation_id, metadata, category, status)
                    VALUES
                        (:user_id, :title, :body, :priority, :conversation_id,
                         CAST(:metadata AS jsonb), 'message', 'pending')
                    RETURNING id, created_at
                """),
                {
                    "user_id": user_id,
                    "title": title,
                    "body": body,
                    "priority": priority,
                    "conversation_id": self._as_uuid(conversation_id),
                    "metadata": meta_json,
                },
            )
            row = result.fetchone()
            if row is None:
                raise RuntimeError("Failed to queue notification")
            notification_id = str(row[0])
            created_at = row[1]

        logger.info(
            f"[NOTIFY] Queued notification {notification_id} for user {user_id}: {title}"
        )

        # Attempt immediate WebSocket delivery
        if self.has_active_connection(user_id):
            message = {
                "type": "notification",
                "id": notification_id,
                "title": title,
                "body": body,
                "priority": priority,
                "category": "message",
                "conversation_id": conversation_id,
                "created_at": created_at.isoformat()
                if created_at
                else datetime.now(timezone.utc).isoformat(),
            }
            sent = await self.broadcast_to_user(user_id, message)
            if sent > 0:
                await self.mark_delivered(notification_id, user_id=user_id)
                logger.info(
                    f"[NOTIFY] Immediately delivered notification {notification_id} via WebSocket"
                )

        return notification_id

    async def get_pending_notifications(self, user_id: str) -> List[Dict[str, Any]]:
        """Fetch all pending notifications for a user, ordered by created_at."""
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT id, title, body, category, priority, metadata,
                           conversation_id, created_at
                    FROM notification_queue
                    WHERE user_id = :user_id AND status = 'pending'
                    ORDER BY created_at ASC
                """),
                {"user_id": user_id},
            )
            notifications = []
            for row in result.fetchall():
                meta = row[5]
                if isinstance(meta, str):
                    meta = json.loads(meta)
                notifications.append(
                    {
                        "id": str(row[0]),
                        "title": row[1],
                        "body": row[2],
                        "category": row[3],
                        "priority": row[4],
                        "metadata": meta or {},
                        "conversation_id": str(row[6]) if row[6] else None,
                        "created_at": row[7].isoformat() if row[7] else None,
                    }
                )
            return notifications

    async def mark_delivered(
        self, notification_id: str, user_id: Optional[str] = None
    ) -> bool:
        """Mark a notification as delivered.

        Idempotent: no-op if already delivered or read.
        If user_id is provided, the update is scoped to that user.
        """
        async with get_db_session() as db:
            if user_id:
                result = await db.execute(
                    text("""
                        UPDATE notification_queue
                        SET status = 'delivered', delivered_at = now()
                        WHERE id = CAST(:id AS uuid)
                          AND user_id = :user_id
                          AND status = 'pending'
                    """),
                    {"id": notification_id, "user_id": user_id},
                )
            else:
                result = await db.execute(
                    text("""
                        UPDATE notification_queue
                        SET status = 'delivered', delivered_at = now()
                        WHERE id = CAST(:id AS uuid) AND status = 'pending'
                    """),
                    {"id": notification_id},
                )
            return int(getattr(result, "rowcount", 0) or 0) > 0

    async def mark_read(
        self, notification_id: str, user_id: Optional[str] = None
    ) -> bool:
        """Mark a notification as read.

        Idempotent: no-op if already read.
        If user_id is provided, the update is scoped to that user.
        """
        async with get_db_session() as db:
            if user_id:
                result = await db.execute(
                    text("""
                        UPDATE notification_queue
                        SET status = 'read', read_at = now()
                        WHERE id = CAST(:id AS uuid)
                          AND user_id = :user_id
                          AND status IN ('pending', 'delivered')
                    """),
                    {"id": notification_id, "user_id": user_id},
                )
            else:
                result = await db.execute(
                    text("""
                        UPDATE notification_queue
                        SET status = 'read', read_at = now()
                        WHERE id = CAST(:id AS uuid) AND status IN ('pending', 'delivered')
                    """),
                    {"id": notification_id},
                )
            return int(getattr(result, "rowcount", 0) or 0) > 0

    async def mark_batch_delivered(self, notification_ids: List[str]) -> int:
        """Mark multiple notifications as delivered. Idempotent."""
        if not notification_ids:
            return 0

        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    UPDATE notification_queue
                    SET status = 'delivered', delivered_at = now()
                    WHERE id = ANY(CAST(:ids AS uuid[]))
                      AND status = 'pending'
                """),
                {"ids": notification_ids},
            )
            count = int(getattr(result, "rowcount", 0) or 0)
            logger.info(
                f"[NOTIFY] Batch marked {count}/{len(notification_ids)} notifications as delivered"
            )
            return count


# Module-level convenience accessor
def get_notification_service() -> NotificationService:
    return NotificationService.get_instance()
