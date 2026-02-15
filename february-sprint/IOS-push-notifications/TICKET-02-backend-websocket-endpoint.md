# TICKET-02: Backend WebSocket Endpoint

**Priority**: High
**Effort**: 30 minutes
**Risk**: Low (new endpoint, no existing code modified)
**Status**: Ready for Implementation
**Depends on**: TICKET-01

---

## Overview

Create a WebSocket endpoint that iOS clients connect to for receiving real-time notifications. On connection, the server flushes any pending notifications from the queue. The connection stays alive with periodic heartbeats.

---

## WebSocket Router

**File**: `margot-backend/app/routers/notifications_ws.py`

```python
"""WebSocket endpoint for real-time notification delivery to iOS clients."""
import asyncio
import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from app.services.notification_service import get_notification_service

logger = logging.getLogger(__name__)

router = APIRouter()

HEARTBEAT_INTERVAL = 30  # seconds
RECONNECT_GRACE_PERIOD = 5  # seconds before marking connection dead


@router.websocket("/api/ws/notifications")
async def notification_websocket(
    websocket: WebSocket,
    user_id: str = Query(...),
):
    """
    WebSocket endpoint for real-time notification delivery.
    
    Connect with: ws://host:8000/api/ws/notifications?user_id=<UUID>
    
    Protocol:
    - Server sends JSON messages with "type" field
    - Types: "notification", "heartbeat", "flush_complete", "ack"
    - Client sends JSON with "type" field  
    - Types: "ack" (acknowledge notification), "pong" (heartbeat response)
    """
    notification_service = get_notification_service()
    
    await websocket.accept()
    logger.info(f"[WS] Notification WebSocket connected for user {user_id}")
    
    # Register this connection
    notification_service.register_connection(user_id, websocket)
    
    try:
        # Flush pending notifications on connect
        await _flush_pending(websocket, user_id, notification_service)
        
        # Start heartbeat task
        heartbeat_task = asyncio.create_task(
            _heartbeat_loop(websocket, user_id)
        )
        
        # Listen for client messages
        try:
            while True:
                data = await websocket.receive_text()
                await _handle_client_message(data, user_id, notification_service)
        except WebSocketDisconnect:
            logger.info(f"[WS] Client disconnected: {user_id}")
        finally:
            heartbeat_task.cancel()
            
    except Exception as e:
        logger.error(f"[WS] Error for user {user_id}: {e}")
    finally:
        notification_service.unregister_connection(user_id, websocket)
        logger.info(f"[WS] Cleaned up WebSocket for user {user_id}")


async def _flush_pending(
    websocket: WebSocket,
    user_id: str,
    notification_service,
) -> None:
    """Send all pending notifications to a newly connected client."""
    pending = await notification_service.get_pending_notifications(user_id)
    
    if not pending:
        await websocket.send_text(json.dumps({
            "type": "flush_complete",
            "count": 0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }))
        return
    
    logger.info(f"[WS] Flushing {len(pending)} pending notifications to {user_id}")
    
    delivered_ids = []
    for notification in pending:
        try:
            await websocket.send_text(json.dumps({
                "type": "notification",
                **notification,
            }))
            delivered_ids.append(notification["id"])
        except Exception as e:
            logger.error(f"[WS] Failed to flush notification {notification['id'][:8]}: {e}")
            break
    
    # Mark flushed notifications as delivered
    if delivered_ids:
        await notification_service.mark_batch_delivered(delivered_ids)
    
    await websocket.send_text(json.dumps({
        "type": "flush_complete",
        "count": len(delivered_ids),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }))


async def _heartbeat_loop(websocket: WebSocket, user_id: str) -> None:
    """Send periodic heartbeats to keep the connection alive."""
    try:
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL)
            try:
                await websocket.send_text(json.dumps({
                    "type": "heartbeat",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }))
            except Exception:
                # Connection dead, exit loop
                break
    except asyncio.CancelledError:
        pass


async def _handle_client_message(
    data: str,
    user_id: str,
    notification_service,
) -> None:
    """Handle incoming messages from the iOS client."""
    try:
        message = json.loads(data)
        msg_type = message.get("type")
        
        if msg_type == "ack":
            # Client acknowledges receiving a notification
            notification_id = message.get("notification_id")
            if notification_id:
                await notification_service.mark_delivered(notification_id)
                logger.debug(f"[WS] ACK received for {notification_id[:8]}")
        
        elif msg_type == "read":
            # Client marks notification as read
            notification_id = message.get("notification_id")
            if notification_id:
                await notification_service.mark_read(notification_id)
                logger.debug(f"[WS] READ received for {notification_id[:8]}")
        
        elif msg_type == "pong":
            # Heartbeat response — connection is alive
            pass
        
        else:
            logger.warning(f"[WS] Unknown message type from {user_id}: {msg_type}")
    
    except json.JSONDecodeError:
        logger.warning(f"[WS] Invalid JSON from {user_id}: {data[:100]}")
```

### Supplementary Clarifications (Common Misreads)

- Keep the route as `@router.websocket("/api/ws/notifications")` and include the router with **no prefix**; do not accidentally produce `/api/api/ws/notifications`.
- `flush_complete` + `mark_batch_delivered(...)` is an intentional optimistic-delivery policy for v1; later `ack` updates are idempotent confirmations.
- `RECONNECT_GRACE_PERIOD` in this draft is optional; remove it if unused to keep lint clean.
- Heartbeat/pong is JSON protocol only (`{"type":"heartbeat"}` / `{"type":"pong"}`), not plain string ping/pong.

---

## Register Router in main.py

**File**: `margot-backend/app/main.py`

Add to imports:
```python
from app.routers import notifications_ws
```

Add router registration (no prefix — WebSocket paths are absolute):
```python
app.include_router(
    notifications_ws.router, tags=["notifications"]
)  # WebSocket notifications
```

---

## WebSocket Message Protocol

### Server → Client

| Type | Fields | Description |
|------|--------|-------------|
| `notification` | `id`, `title`, `body`, `category`, `priority`, `metadata`, `conversation_id`, `created_at` | New notification to display |
| `heartbeat` | `timestamp` | Keep-alive ping (every 30s) |
| `flush_complete` | `count`, `timestamp` | All pending notifications have been sent |

### Client → Server

| Type | Fields | Description |
|------|--------|-------------|
| `ack` | `notification_id` | Acknowledge receipt of notification |
| `read` | `notification_id` | Notification was read/tapped by user |
| `pong` | (none) | Heartbeat response |

---

## Testing

```python
# Quick WebSocket test with websocat or Python
import asyncio
import websockets
import json

async def test_ws():
    uri = "ws://localhost:8000/api/ws/notifications?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e"
    async with websockets.connect(uri) as ws:
        # Should receive flush_complete immediately
        msg = await ws.recv()
        print(f"Received: {msg}")
        
        # Wait for heartbeat
        msg = await asyncio.wait_for(ws.recv(), timeout=35)
        print(f"Heartbeat: {msg}")

asyncio.run(test_ws())
```

```bash
# Install websocat for quick CLI testing
brew install websocat

# Connect and watch notifications
websocat "ws://localhost:8000/api/ws/notifications?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e"
```

---

## Success Criteria

- [ ] WebSocket accepts connections with user_id query param
- [ ] Pending notifications flush on connect
- [ ] Heartbeats send every 30 seconds
- [ ] Client ACK/READ messages update notification status in DB
- [ ] Connection cleanup happens on disconnect
- [ ] Multiple simultaneous connections for same user work
- [ ] New notifications pushed in real-time while connected (test with TICKET-01 queue method)

---

## Rollback

- Remove `notifications_ws.py`
- Remove router registration from `main.py`
- No other files affected
