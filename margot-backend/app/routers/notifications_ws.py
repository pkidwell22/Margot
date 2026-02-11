"""WebSocket endpoint for real-time notification delivery."""
import asyncio
import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.notification_service import get_notification_service

logger = logging.getLogger(__name__)

router = APIRouter()

HEARTBEAT_INTERVAL = 30  # seconds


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
            await websocket.send_json(message)
            delivered_ids.append(notification["id"])

        # Mark all flushed notifications as delivered (idempotent)
        if delivered_ids:
            await service.mark_batch_delivered(delivered_ids)

        await websocket.send_json({"type": "flush_complete", "count": len(delivered_ids)})
        logger.info(f"[WS] Flushed {len(delivered_ids)} pending notifications to user {user_id}")

        # Start heartbeat + message receive concurrently
        heartbeat_task = asyncio.create_task(_heartbeat_loop(websocket))

        try:
            while True:
                raw = await websocket.receive_text()
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    logger.warning(f"[WS] Invalid JSON from user {user_id}: {raw[:100]}")
                    continue

                msg_type = data.get("type")

                if msg_type == "ack":
                    notification_id = data.get("notification_id")
                    if notification_id:
                        await service.mark_delivered(notification_id)

                elif msg_type == "read":
                    notification_id = data.get("notification_id")
                    if notification_id:
                        await service.mark_read(notification_id)

                elif msg_type == "pong":
                    pass  # keepalive response, no action needed

                else:
                    logger.debug(f"[WS] Unknown message type from user {user_id}: {msg_type}")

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


async def _heartbeat_loop(websocket: WebSocket) -> None:
    """Send heartbeat messages every HEARTBEAT_INTERVAL seconds."""
    try:
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL)
            await websocket.send_json({
                "type": "heartbeat",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
    except asyncio.CancelledError:
        raise
    except Exception:
        pass  # Connection closed, heartbeat loop ends naturally
