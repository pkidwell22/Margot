"""WebSocket endpoint for real-time notification delivery."""

import asyncio
import json
import logging
import time
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import text

from app.database import get_db_session
from app.services.notification_service import get_notification_service

logger = logging.getLogger(__name__)

router = APIRouter()

HEARTBEAT_INTERVAL = 30  # seconds
PONG_TIMEOUT_MULTIPLIER = 2  # close connection if no pong for 2 * HEARTBEAT_INTERVAL


@router.websocket("/api/ws/notifications")
async def notifications_websocket(websocket: WebSocket, user_id: str):
    """WebSocket endpoint for push notification delivery.

    Protocol:
        Server -> Client:
            {"type": "notification", "id", "title", "body", "priority", "category", "conversation_id", "created_at"}
            {"type": "heartbeat", "timestamp": "..."}
            {"type": "flush_complete", "count": N}
        Client -> Server:
            {"type": "ack", "notification_id": "..."}
            {"type": "read", "notification_id": "..."}
            {"type": "pong"}
    """
    await websocket.accept()

    service = get_notification_service()
    service.register_connection(user_id, websocket)

    logger.info(f"[WS] Notification WebSocket connected for user {user_id}")

    try:
        # Flush pending notifications on connect
        pending = await service.get_pending_notifications(user_id)
        delivered_ids = []

        for notification in pending:
            message = {
                "type": "notification",
                "id": notification["id"],
                "title": notification["title"],
                "body": notification["body"],
                "priority": notification["priority"],
                "category": notification["category"],
                "conversation_id": notification.get("conversation_id"),
                "created_at": notification.get("created_at"),
            }
            # Include event_id from metadata if orchestrator stored it
            meta = notification.get("metadata") or {}
            if meta.get("event_id"):
                message["event_id"] = meta["event_id"]
            await websocket.send_json(message)
            delivered_ids.append(notification["id"])

        # Mark all flushed notifications as delivered (idempotent)
        if delivered_ids:
            await service.mark_batch_delivered(delivered_ids)

        await websocket.send_json(
            {"type": "flush_complete", "count": len(delivered_ids)}
        )
        logger.info(
            f"[WS] Flushed {len(delivered_ids)} pending notifications to user {user_id}"
        )

        # Shared mutable state for pong tracking
        last_pong_at = {"ts": time.monotonic()}

        # Start heartbeat + message receive concurrently
        heartbeat_task = asyncio.create_task(_heartbeat_loop(websocket, last_pong_at))

        try:
            while True:
                raw = await websocket.receive_text()
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    logger.warning(
                        f"[WS] Invalid JSON from user {user_id}: {raw[:100]}"
                    )
                    continue

                msg_type = data.get("type")

                if msg_type == "ack":
                    notification_id = data.get("notification_id")
                    event_id = data.get("event_id")
                    if notification_id:
                        await service.mark_delivered(notification_id, user_id=user_id)
                    if event_id:
                        await _mark_event_acked(event_id, user_id)

                elif msg_type == "read":
                    notification_id = data.get("notification_id")
                    event_id = data.get("event_id")
                    if notification_id:
                        await service.mark_read(notification_id, user_id=user_id)
                    if event_id:
                        await _mark_event_read(event_id, user_id)

                elif msg_type == "pong":
                    last_pong_at["ts"] = time.monotonic()

                else:
                    logger.debug(
                        f"[WS] Unknown message type from user {user_id}: {msg_type}"
                    )

        finally:
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass

    except WebSocketDisconnect:
        logger.info(f"[WS] Notification WebSocket disconnected for user {user_id}")
    except Exception as e:
        logger.error(f"[WS] WebSocket error for user {user_id}: {e}")
    finally:
        service.unregister_connection(user_id, websocket)


async def _heartbeat_loop(websocket: WebSocket, last_pong_at: dict) -> None:
    """Send heartbeat messages every HEARTBEAT_INTERVAL seconds.

    Closes the connection if no pong received within PONG_TIMEOUT_MULTIPLIER * HEARTBEAT_INTERVAL,
    preventing zombie WebSocket connections.
    """
    pong_timeout = HEARTBEAT_INTERVAL * PONG_TIMEOUT_MULTIPLIER
    try:
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL)

            # Check for pong timeout (zombie connection detection)
            if (time.monotonic() - last_pong_at["ts"]) > pong_timeout:
                logger.warning("[WS] Pong timeout — closing zombie connection")
                await websocket.close(code=1000, reason="pong_timeout")
                return

            await websocket.send_json(
                {
                    "type": "heartbeat",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
    except asyncio.CancelledError:
        raise
    except Exception:
        pass  # Connection closed, heartbeat loop ends naturally


async def _mark_event_acked(event_id: str, user_id: str) -> None:
    """Mark WS delivery attempt rows as acked (channel-specific, user-scoped)."""
    try:
        async with get_db_session() as db:
            await db.execute(
                text("""
                    UPDATE notification_delivery_attempts
                    SET acked_at = NOW(), updated_at = NOW()
                    WHERE event_id = CAST(:event_id AS uuid)
                      AND channel = 'ws'
                      AND acked_at IS NULL
                      AND event_id IN (
                          SELECT id FROM notification_events
                          WHERE user_id = :user_id
                      )
                """),
                {"event_id": event_id, "user_id": user_id},
            )
    except Exception as exc:
        logger.warning(f"[WS] Failed to mark event acked: {exc}")


async def _mark_event_read(event_id: str, user_id: str) -> None:
    """Mark all delivery attempt rows for event as read (event-wide, user-scoped)."""
    try:
        async with get_db_session() as db:
            await db.execute(
                text("""
                    UPDATE notification_delivery_attempts
                    SET read_at = NOW(), updated_at = NOW()
                    WHERE event_id = CAST(:event_id AS uuid)
                      AND read_at IS NULL
                      AND event_id IN (
                          SELECT id FROM notification_events
                          WHERE user_id = :user_id
                      )
                """),
                {"event_id": event_id, "user_id": user_id},
            )
    except Exception as exc:
        logger.warning(f"[WS] Failed to mark event read: {exc}")
