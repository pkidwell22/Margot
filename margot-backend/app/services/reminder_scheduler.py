"""Reminder CRUD service for creating, cancelling, and querying scheduled reminders."""

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from app.database import get_db_session

logger = logging.getLogger(__name__)


class ReminderScheduler:
    """CRUD operations for scheduled_reminders table."""

    async def create_reminder(
        self,
        user_id: str,
        title: str,
        body: str,
        due_at: datetime,
        priority: str = "normal",
        conversation_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create a new scheduled reminder.

        Returns the reminder dict. If idempotency_key already exists for
        this user, returns the existing reminder instead of duplicating.

        Raises ValueError if due_at is in the past.
        """
        now = datetime.now(timezone.utc)

        if due_at.tzinfo is None:
            due_at = due_at.replace(tzinfo=timezone.utc)

        if due_at < now:
            raise ValueError("due_at cannot be in the past")

        if idempotency_key is None:
            idempotency_key = uuid.uuid4().hex

        async with get_db_session() as db:
            # Check for existing reminder with same idempotency key
            existing = await db.execute(
                text("""
                    SELECT id, status, due_at, idempotency_key
                    FROM scheduled_reminders
                    WHERE user_id = :user_id AND idempotency_key = :idempotency_key
                """),
                {"user_id": user_id, "idempotency_key": idempotency_key},
            )
            row = existing.mappings().first()
            if row:
                logger.info(
                    f"[REMINDER] Idempotent hit for key={idempotency_key}, returning existing id={row['id']}"
                )
                return {
                    "reminder_id": str(row["id"]),
                    "status": row["status"],
                    "due_at": row["due_at"].isoformat() if row["due_at"] else None,
                    "idempotency_key": row["idempotency_key"],
                }

            # Insert new reminder
            result = await db.execute(
                text("""
                    INSERT INTO scheduled_reminders
                        (user_id, title, body, due_at, priority, conversation_id,
                         idempotency_key, metadata, created_at, updated_at)
                    VALUES
                        (:user_id, :title, :body, :due_at, :priority, :conversation_id,
                         :idempotency_key, CAST(:metadata AS jsonb), NOW(), NOW())
                    RETURNING id, status, due_at, idempotency_key
                """),
                {
                    "user_id": user_id,
                    "title": title,
                    "body": body,
                    "due_at": due_at,
                    "priority": priority,
                    "conversation_id": uuid.UUID(conversation_id) if conversation_id else None,
                    "idempotency_key": idempotency_key,
                    "metadata": "{}" if metadata is None else __import__("json").dumps(metadata),
                },
            )
            row = result.mappings().first()
            logger.info(f"[REMINDER] Created reminder id={row['id']} due_at={due_at}")
            return {
                "reminder_id": str(row["id"]),
                "status": row["status"],
                "due_at": row["due_at"].isoformat() if row["due_at"] else None,
                "idempotency_key": row["idempotency_key"],
            }

    async def cancel_reminder(self, reminder_id: str, user_id: str) -> bool:
        """Cancel a reminder. Returns True if a row was updated.

        Allows cancelling reminders in both 'scheduled' and 'retry_wait' states.
        """
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    UPDATE scheduled_reminders
                    SET status = 'cancelled',
                        cancelled_at = NOW(),
                        lock_owner = NULL,
                        lock_expires_at = NULL,
                        updated_at = NOW()
                    WHERE id = :reminder_id
                      AND user_id = :user_id
                      AND status IN ('scheduled', 'retry_wait')
                """),
                {"reminder_id": uuid.UUID(reminder_id), "user_id": user_id},
            )
            cancelled = result.rowcount > 0
            if cancelled:
                logger.info(f"[REMINDER] Cancelled reminder id={reminder_id}")
            else:
                logger.info(f"[REMINDER] Cancel no-op for id={reminder_id} (not cancellable or not found)")
            return cancelled

    async def get_reminder(self, reminder_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        """Get a single reminder by ID, scoped to user."""
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT id, user_id, conversation_id, title, body, due_at,
                           priority, status, idempotency_key, attempt_count,
                           max_attempts, next_attempt_at, last_error, metadata,
                           created_at, updated_at, completed_at, cancelled_at
                    FROM scheduled_reminders
                    WHERE id = :reminder_id AND user_id = :user_id
                """),
                {"reminder_id": uuid.UUID(reminder_id), "user_id": user_id},
            )
            row = result.mappings().first()
            if not row:
                return None
            return self._row_to_dict(row)

    async def list_reminders(
        self,
        user_id: str,
        states: Optional[List[str]] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """List reminders for a user, optionally filtered by status."""
        async with get_db_session() as db:
            if states:
                result = await db.execute(
                    text("""
                        SELECT id, user_id, conversation_id, title, body, due_at,
                               priority, status, idempotency_key, attempt_count,
                               max_attempts, next_attempt_at, last_error, metadata,
                               created_at, updated_at, completed_at, cancelled_at
                        FROM scheduled_reminders
                        WHERE user_id = :user_id AND status = ANY(:states)
                        ORDER BY due_at ASC
                        LIMIT :limit
                    """),
                    {"user_id": user_id, "states": states, "limit": limit},
                )
            else:
                result = await db.execute(
                    text("""
                        SELECT id, user_id, conversation_id, title, body, due_at,
                               priority, status, idempotency_key, attempt_count,
                               max_attempts, next_attempt_at, last_error, metadata,
                               created_at, updated_at, completed_at, cancelled_at
                        FROM scheduled_reminders
                        WHERE user_id = :user_id
                        ORDER BY due_at ASC
                        LIMIT :limit
                    """),
                    {"user_id": user_id, "limit": limit},
                )
            return [self._row_to_dict(row) for row in result.mappings().all()]

    @staticmethod
    def _row_to_dict(row) -> Dict[str, Any]:
        """Convert a DB row mapping to a serializable dict."""
        def _fmt(val):
            if val is None:
                return None
            if isinstance(val, datetime):
                return val.isoformat()
            if isinstance(val, uuid.UUID):
                return str(val)
            return val

        return {
            "id": str(row["id"]),
            "user_id": row["user_id"],
            "conversation_id": str(row["conversation_id"]) if row["conversation_id"] else None,
            "title": row["title"],
            "body": row["body"],
            "due_at": _fmt(row["due_at"]),
            "priority": row["priority"],
            "status": row["status"],
            "idempotency_key": row["idempotency_key"],
            "attempt_count": row["attempt_count"],
            "max_attempts": row["max_attempts"],
            "next_attempt_at": _fmt(row["next_attempt_at"]),
            "last_error": row["last_error"],
            "metadata": row["metadata"],
            "created_at": _fmt(row["created_at"]),
            "updated_at": _fmt(row["updated_at"]),
            "completed_at": _fmt(row["completed_at"]),
            "cancelled_at": _fmt(row["cancelled_at"]),
        }
