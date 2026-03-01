"""Notification orchestrator — evaluates WS/APNs channels and dispatches.

Sits between the reminder worker (or immediate send_notification) and the
actual delivery channels (WebSocket broadcast, APNs push).  Creates
notification_events + delivery_attempts rows for full audit trail.
"""

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import text

from app.config import settings
from app.database import get_db_session

logger = logging.getLogger(__name__)

# In-process counters for observability (exposed via GET /api/notifications/stats).
# NOTE: These are process-local. If the reminder worker runs in a separate process,
# its counters won't be visible here. For cross-process observability, add a shared
# store (Redis, DB table) or a metrics backend (Prometheus, etc.) in a future phase.
_dispatch_counters = {
    "total": 0,
    "ws_accepted": 0,
    "ws_no_route": 0,
    "apns_accepted": 0,
    "apns_failed_permanent": 0,
    "apns_failed_retryable": 0,
    "apns_no_tokens": 0,
    "deduped": 0,
}


def get_dispatch_counters() -> dict:
    """Return a snapshot of dispatch counters."""
    return dict(_dispatch_counters)


@dataclass
class DispatchResult:
    event_id: str
    ws_sent: bool
    apns_sent: bool
    legacy_notification_id: Optional[str] = None
    has_retryable_failure: bool = False


class NotificationOrchestrator:
    """Singleton notification dispatch orchestrator."""

    _instance: Optional["NotificationOrchestrator"] = None

    @classmethod
    def get_instance(cls) -> "NotificationOrchestrator":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def dispatch(
        self,
        user_id: str,
        title: str,
        body: str,
        event_type: str = "reminder",  # "reminder" | "immediate"
        priority: str = "normal",
        conversation_id: Optional[str] = None,
        reminder_id: Optional[str] = None,
        dedupe_key: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> DispatchResult:
        """Dispatch a notification through the best available channel(s).

        1. Generate dedupe_key if not provided
        2. Create/reuse notification_events row (idempotent via dedupe_key)
        3. Insert legacy notification_queue row (only for new events)
        4. Evaluate channel (WS connected? dual-send critical?)
        5. Deliver via WS and/or APNs
        6. Return DispatchResult
        """
        # 1. Dedupe key
        if dedupe_key is None:
            if reminder_id:
                dedupe_key = f"reminder:{reminder_id}"
            else:
                dedupe_key = f"immediate:{uuid.uuid4().hex}"

        # Store priority in payload (notification_events has no priority column)
        merged_payload = dict(payload or {})
        merged_payload["priority"] = priority

        # 2. Create or reuse notification event
        event_id, created_at, is_new = await self._upsert_event(
            user_id=user_id,
            title=title,
            body=body,
            event_type=event_type,
            conversation_id=conversation_id,
            reminder_id=reminder_id,
            dedupe_key=dedupe_key,
            payload=merged_payload,
        )

        # 3. Insert into legacy notification_queue only for NEW events
        #    (on dedupe hit, look up existing row to avoid null id in WS messages)
        legacy_id = None
        if is_new:
            legacy_id = await self._insert_legacy_queue(
                user_id=user_id,
                title=title,
                body=body,
                priority=priority,
                conversation_id=conversation_id,
                event_id=event_id,
            )
        else:
            legacy_id = await self._get_legacy_id_for_event(event_id)
            if not legacy_id:
                # Edge case: event exists but legacy row missing (e.g. purged) — create one
                legacy_id = await self._insert_legacy_queue(
                    user_id=user_id,
                    title=title,
                    body=body,
                    priority=priority,
                    conversation_id=conversation_id,
                    event_id=event_id,
                )

        # 4. Evaluate channel
        from app.services.notification_service import NotificationService
        service = NotificationService.get_instance()
        ws_connected = service.has_active_connection(user_id)

        send_ws = False
        send_apns = False

        if settings.dual_send_critical_enabled and priority == "critical":
            send_ws = ws_connected
            send_apns = True
        elif ws_connected:
            send_ws = True
            send_apns = False
        else:
            send_ws = False
            send_apns = True

        ws_sent = False
        apns_sent = False
        has_retryable = False

        # 5a. WS delivery
        if send_ws:
            ws_sent = await self._deliver_ws(
                user_id=user_id,
                event_id=event_id,
                legacy_id=legacy_id,
                title=title,
                body=body,
                priority=priority,
                conversation_id=conversation_id,
                reminder_id=reminder_id,
                created_at=created_at,
                service=service,
            )
            if not ws_sent:
                # WS broadcast returned 0 — fall back to APNs
                send_apns = True

        # Update legacy queue status if WS succeeded
        if ws_sent and legacy_id:
            await self._update_legacy_delivered(legacy_id)

        # 5b. APNs delivery
        if send_apns:
            # LOBSTER-13: Thread extra_payload from dispatch payload to APNs
            extra_payload = (payload or {}).get("extra_payload")
            apns_sent, has_retryable = await self._deliver_apns(
                user_id=user_id,
                event_id=event_id,
                legacy_id=legacy_id,
                title=title,
                body=body,
                priority=priority,
                conversation_id=conversation_id,
                reminder_id=reminder_id,
                extra_payload=extra_payload,
            )

        # Mark legacy queue as delivered after successful APNs delivery
        # so WS reconnect flush doesn't re-send the same notification
        if apns_sent and legacy_id:
            await self._update_legacy_delivered(legacy_id)

        # Update counters
        _dispatch_counters["total"] += 1
        if not is_new:
            _dispatch_counters["deduped"] += 1
        if ws_sent:
            _dispatch_counters["ws_accepted"] += 1
        elif send_ws and not ws_sent:
            _dispatch_counters["ws_no_route"] += 1

        channel = "ws+apns" if ws_sent and apns_sent else "ws" if ws_sent else "apns"
        logger.info(
            f"[DISPATCH] event_id={event_id} channel={channel} "
            f"status={'accepted' if (ws_sent or apns_sent) else 'no_route'} "
            f"dedupe={'hit' if not is_new else 'miss'} reminder_id={reminder_id}"
        )
        logger.info("[METRICS] dispatch_result", extra={
            "metric": "dispatch_result",
            "event_id": event_id,
            "channel": channel,
            "priority": priority,
            "is_dedupe": not is_new,
        })

        return DispatchResult(
            event_id=event_id,
            ws_sent=ws_sent,
            apns_sent=apns_sent,
            legacy_notification_id=legacy_id,
            has_retryable_failure=has_retryable,
        )

    # ── Internal ──

    async def _upsert_event(
        self,
        user_id: str,
        title: str,
        body: str,
        event_type: str,
        conversation_id: Optional[str],
        reminder_id: Optional[str],
        dedupe_key: str,
        payload: Optional[Dict[str, Any]],
    ) -> tuple:
        """INSERT ... ON CONFLICT (dedupe_key) DO NOTHING, then SELECT.

        Returns (event_id, created_at, is_new).
        """
        payload_json = json.dumps(payload or {})
        conv_uuid = uuid.UUID(conversation_id) if conversation_id else None
        rem_uuid = uuid.UUID(reminder_id) if reminder_id else None

        async with get_db_session() as db:
            # Try insert (no priority/due_at — not in schema)
            result = await db.execute(
                text("""
                    INSERT INTO notification_events
                        (user_id, event_type, title, body,
                         conversation_id, reminder_id, dedupe_key, payload)
                    VALUES
                        (:user_id, :event_type, :title, :body,
                         :conversation_id, :reminder_id, :dedupe_key,
                         CAST(:payload AS jsonb))
                    ON CONFLICT (dedupe_key) DO NOTHING
                    RETURNING id, created_at
                """),
                {
                    "user_id": user_id,
                    "event_type": event_type,
                    "title": title,
                    "body": body,
                    "conversation_id": conv_uuid,
                    "reminder_id": rem_uuid,
                    "dedupe_key": dedupe_key,
                    "payload": payload_json,
                },
            )
            row = result.fetchone()
            if row:
                return str(row[0]), row[1], True  # is_new=True

            # Conflict — fetch existing
            result = await db.execute(
                text("""
                    SELECT id, created_at
                    FROM notification_events
                    WHERE dedupe_key = :dedupe_key
                """),
                {"dedupe_key": dedupe_key},
            )
            row = result.fetchone()
            return str(row[0]), row[1], False  # is_new=False

    async def _insert_legacy_queue(
        self,
        user_id: str,
        title: str,
        body: str,
        priority: str,
        conversation_id: Optional[str],
        event_id: str,
    ) -> str:
        """Direct INSERT into notification_queue for backward compat.

        Stores event_id in metadata so reconnect flush can include it.
        Does NOT call queue_notification() to avoid double WS broadcast.
        """
        conv_uuid = uuid.UUID(conversation_id) if conversation_id else None
        metadata_json = json.dumps({"event_id": event_id})
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    INSERT INTO notification_queue
                        (user_id, title, body, priority, conversation_id,
                         metadata, category, status)
                    VALUES
                        (:user_id, :title, :body, :priority, :conversation_id,
                         CAST(:metadata AS jsonb), 'message', 'pending')
                    RETURNING id
                """),
                {
                    "user_id": user_id,
                    "title": title,
                    "body": body,
                    "priority": priority,
                    "conversation_id": conv_uuid,
                    "metadata": metadata_json,
                },
            )
            row = result.fetchone()
            return str(row[0])

    async def _get_legacy_id_for_event(self, event_id: str) -> Optional[str]:
        """Look up the notification_queue row created on first dispatch for this event.

        The event_id is stored in the queue row's metadata JSONB by _insert_legacy_queue.
        Returns None if no matching row (e.g. legacy queue was purged).
        """
        try:
            async with get_db_session() as db:
                result = await db.execute(
                    text("""
                        SELECT id FROM notification_queue
                        WHERE metadata ->> 'event_id' = :event_id
                        LIMIT 1
                    """),
                    {"event_id": event_id},
                )
                row = result.fetchone()
                return str(row[0]) if row else None
        except Exception as exc:
            logger.warning(f"[ORCHESTRATOR] Failed to look up legacy queue row: {exc}")
            return None

    async def _update_legacy_delivered(self, legacy_id: str):
        """Mark legacy notification_queue row as delivered after WS success."""
        try:
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        UPDATE notification_queue
                        SET status = 'delivered', delivered_at = NOW()
                        WHERE id = CAST(:id AS uuid) AND status = 'pending'
                    """),
                    {"id": legacy_id},
                )
        except Exception as exc:
            logger.warning(f"[ORCHESTRATOR] Failed to update legacy queue: {exc}")

    async def _deliver_ws(
        self,
        user_id: str,
        event_id: str,
        legacy_id: Optional[str],
        title: str,
        body: str,
        priority: str,
        conversation_id: Optional[str],
        reminder_id: Optional[str],
        created_at: Optional[datetime],
        service,
    ) -> bool:
        """Attempt WebSocket delivery. Returns True if at least 1 connection received it."""
        attempt_no = await self._next_attempt_no(event_id, "ws")

        # Insert attempt row: sending
        await self._insert_attempt(
            event_id=event_id,
            channel="ws",
            attempt_no=attempt_no,
            status="sending",
        )

        message = {
            "type": "notification",
            "id": legacy_id,
            "event_id": event_id,
            "title": title,
            "body": body,
            "priority": priority,
            "category": "message",
            "conversation_id": conversation_id,
            "reminder_id": reminder_id,
            "created_at": created_at.isoformat() if created_at else datetime.now(timezone.utc).isoformat(),
        }

        sent = await service.broadcast_to_user(user_id, message)

        if sent > 0:
            await self._update_attempt_status(event_id, "ws", attempt_no, "accepted")
            logger.info(f"[ORCHESTRATOR] WS delivered event_id={event_id} to {sent} connections")
            return True
        else:
            await self._update_attempt_status(event_id, "ws", attempt_no, "no_route")
            logger.info(f"[ORCHESTRATOR] WS delivery failed (0 connections) event_id={event_id}")
            return False

    async def _deliver_apns(
        self,
        user_id: str,
        event_id: str,
        legacy_id: Optional[str],
        title: str,
        body: str,
        priority: str,
        conversation_id: Optional[str],
        reminder_id: Optional[str],
        extra_payload: Optional[Dict[str, Any]] = None,
    ) -> tuple:
        """Attempt APNs delivery. Returns (any_accepted, has_retryable)."""
        from app.services.apns_service import ApnsService, ApnsResult

        apns = ApnsService.get_instance()
        results = await apns.send_to_user(
            user_id=user_id,
            title=title,
            body=body,
            event_id=event_id,
            notification_id=legacy_id,
            priority=priority,
            conversation_id=conversation_id,
            reminder_id=reminder_id,
            extra_payload=extra_payload,
        )

        any_accepted = False
        has_retryable = False

        # Get the next attempt_no base for this event+channel to avoid
        # collisions with prior dispatch attempts (retry scenarios)
        base_attempt_no = await self._next_attempt_no(event_id, "apns")

        for i, r in enumerate(results):
            attempt_no = base_attempt_no + i

            # Map ApnsResult → attempt status + update counters
            if r.result == ApnsResult.ACCEPTED:
                status = "accepted"
                any_accepted = True
                _dispatch_counters["apns_accepted"] += 1
            elif r.result == ApnsResult.PERMANENT_FAILURE:
                status = "failed_permanent"
                _dispatch_counters["apns_failed_permanent"] += 1
            elif r.result == ApnsResult.RETRYABLE_FAILURE:
                status = "failed_retryable"
                has_retryable = True
                _dispatch_counters["apns_failed_retryable"] += 1
            elif r.result == ApnsResult.NO_TOKENS:
                status = "no_route"
                _dispatch_counters["apns_no_tokens"] += 1
            elif r.result == ApnsResult.DISABLED:
                status = "skipped"
            else:
                status = "failed_retryable"
                has_retryable = True
                _dispatch_counters["apns_failed_retryable"] += 1

            # Build provider_response JSONB for audit trail
            provider_resp = {}
            if r.apns_id:
                provider_resp["apns_id"] = r.apns_id
            if r.status_code is not None:
                provider_resp["http_status"] = r.status_code

            await self._insert_attempt(
                event_id=event_id,
                channel="apns",
                attempt_no=attempt_no,
                status=status,
                device_token_id=r.device_token_id,
                provider_status_code=r.status_code,
                error_code=r.reason if status in ("failed_permanent", "failed_retryable") else None,
                error_message=r.reason,
                provider_response=provider_resp if provider_resp else None,
            )

        return any_accepted, has_retryable

    async def _next_attempt_no(self, event_id: str, channel: str) -> int:
        """Get the next attempt_no for a given (event_id, channel) pair.

        Returns 1 if no prior attempts exist, otherwise max(attempt_no) + 1.
        This prevents ON CONFLICT DO NOTHING from silently dropping retry rows.
        """
        try:
            async with get_db_session() as db:
                result = await db.execute(
                    text("""
                        SELECT COALESCE(MAX(attempt_no), 0) + 1
                        FROM notification_delivery_attempts
                        WHERE event_id = CAST(:event_id AS uuid)
                          AND channel = :channel
                    """),
                    {"event_id": event_id, "channel": channel},
                )
                row = result.fetchone()
                return int(row[0]) if row and row[0] is not None else 1
        except Exception as exc:
            logger.warning(f"[ORCHESTRATOR] Failed to get next attempt_no: {exc}")
            return 1

    async def _insert_attempt(
        self,
        event_id: str,
        channel: str,
        attempt_no: int,
        status: str,
        device_token_id: Optional[str] = None,
        provider_status_code: Optional[int] = None,
        error_code: Optional[str] = None,
        error_message: Optional[str] = None,
        provider_response: Optional[Dict[str, Any]] = None,
    ):
        """Insert a notification_delivery_attempts row.

        Column names match migration a3b1c2d4e5f6:
          provider_status_code, provider_response (JSONB),
          error_code, error_message.
        """
        try:
            dt_id = uuid.UUID(device_token_id) if device_token_id else None
            resp_json = json.dumps(provider_response) if provider_response else None
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        INSERT INTO notification_delivery_attempts
                            (event_id, channel, attempt_no, device_token_id,
                             status, provider_status_code, error_code,
                             error_message, provider_response)
                        VALUES
                            (CAST(:event_id AS uuid), :channel, :attempt_no,
                             :device_token_id, :status, :provider_status_code,
                             :error_code, :error_message,
                             CAST(:provider_response AS jsonb))
                        ON CONFLICT DO NOTHING
                    """),
                    {
                        "event_id": event_id,
                        "channel": channel,
                        "attempt_no": attempt_no,
                        "device_token_id": dt_id,
                        "status": status,
                        "provider_status_code": provider_status_code,
                        "error_code": error_code,
                        "error_message": error_message,
                        "provider_response": resp_json,
                    },
                )
        except Exception as exc:
            logger.warning(
                f"[ORCHESTRATOR] Failed to insert delivery attempt: {exc}"
            )

    async def _update_attempt_status(
        self,
        event_id: str,
        channel: str,
        attempt_no: int,
        status: str,
    ):
        """Update an existing attempt row status."""
        try:
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        UPDATE notification_delivery_attempts
                        SET status = :status, updated_at = NOW()
                        WHERE event_id = CAST(:event_id AS uuid)
                          AND channel = :channel
                          AND attempt_no = :attempt_no
                    """),
                    {
                        "event_id": event_id,
                        "channel": channel,
                        "attempt_no": attempt_no,
                        "status": status,
                    },
                )
        except Exception as exc:
            logger.warning(
                f"[ORCHESTRATOR] Failed to update attempt status: {exc}"
            )
