"""Device registration router for iOS push notifications.

Table: device_registrations — Legacy WS connection tracking (synthetic ios-local-* tokens).
    Written by /devices/register on every WS connect. Used to track which devices
    have active WebSocket connections.

Table: device_push_tokens  — APNs token storage (real Apple device tokens).
    Written by /devices/apns-token. Used by ApnsService to send real push
    notifications via Apple Push Notification service.

These tables serve different purposes and should NOT be merged yet.
"""

import hashlib
import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text

from app.database import get_db_session
from app.services.notification_service import get_notification_service

logger = logging.getLogger(__name__)

router = APIRouter()


async def get_user_id(
    x_user_id: Optional[str] = Header(None),
    user_id: Optional[str] = Query(None),
) -> str:
    """Resolve user identity from X-User-Id header or query param.

    If both are present, they must match. Returns 401 if neither is provided.
    """
    header = (x_user_id or "").strip()
    query = (user_id or "").strip()

    if header and query and header != query:
        logger.warning(
            f"[AUTH] user_id mismatch: header={header[:8]}… query={query[:8]}…"
        )
        raise HTTPException(status_code=401, detail="User identity mismatch")

    resolved = header or query
    if not resolved:
        raise HTTPException(status_code=401, detail="Missing user identification")
    return resolved


class DeviceRegistration(BaseModel):
    """Device registration request from iOS app."""

    device_token: str
    user_id: str
    platform: str = "ios"
    app_version: Optional[str] = None


class DeviceRegistrationResponse(BaseModel):
    """Response for device registration."""

    success: bool
    message: str
    device_id: Optional[str] = None


@router.post(
    "/devices/register", response_model=DeviceRegistrationResponse, deprecated=True
)
async def register_device(
    registration: DeviceRegistration,
    resolved_user_id: str = Depends(get_user_id),
):
    """Register a device for push notifications (DB-backed).

    Deprecated: Writes to legacy device_registrations table (WS tracking).
    For APNs push tokens, use POST /devices/apns-token instead.
    """
    if registration.user_id != resolved_user_id:
        raise HTTPException(status_code=401, detail="User identity mismatch")

    try:
        service = get_notification_service()
        device_id = await service.register_device(
            user_id=registration.user_id,
            device_token=registration.device_token,
            platform=registration.platform,
            app_version=registration.app_version,
        )

        logger.info(
            f"[DEVICES] Registered device for user {registration.user_id} (platform: {registration.platform})"
        )

        return DeviceRegistrationResponse(
            success=True,
            message="Device registered successfully",
            device_id=device_id,
        )
    except Exception as e:
        logger.error(f"[DEVICES] Registration failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/devices/{device_token}", deprecated=True)
async def unregister_device(
    device_token: str,
    user_id: str = Depends(get_user_id),
):
    """Unregister a device from push notifications.

    Deprecated: Operates on legacy device_registrations table.
    For APNs tokens, use DELETE /devices/apns-token/{token_hash} instead.
    """
    service = get_notification_service()
    count = await service.unregister_device(device_token, user_id=user_id)

    if count > 0:
        return {"success": True, "message": f"Deactivated {count} device(s)"}
    else:
        return {"success": False, "message": "Device not found"}


@router.get("/devices/user/{user_id}", deprecated=True)
async def get_user_devices(
    user_id: str,
    x_user_id: Optional[str] = Header(None),
):
    """Get all registered devices for a user.

    Deprecated: Reads from legacy device_registrations table.
    """
    header_user = (x_user_id or "").strip()
    if not header_user:
        raise HTTPException(status_code=401, detail="Missing user identification")
    if user_id != header_user:
        raise HTTPException(status_code=401, detail="User identity mismatch")

    service = get_notification_service()
    devices = await service.get_user_devices(user_id)

    return {
        "user_id": user_id,
        "device_count": len(devices),
        "devices": devices,
    }


# ── APNs Token Registration ──


class ApnsTokenRegistration(BaseModel):
    """APNs device token registration request."""

    token: str
    platform: str = "ios"
    bundle_id: str = "com.mountainmeadowsystems.margot"
    apns_environment: str = "sandbox"
    app_version: Optional[str] = None
    os_version: Optional[str] = None
    device_model: Optional[str] = None


@router.post("/devices/apns-token")
async def register_apns_token(
    registration: ApnsTokenRegistration,
    user_id: str = Depends(get_user_id),
):
    """Register an APNs device token for push notifications.

    Writes to device_push_tokens table. Upserts on (user_id, token_hash)
    so repeated registrations with the same token are idempotent.

    Accepts user identity via X-User-Id header (preferred) or user_id query param.
    """
    token_hash = hashlib.sha256(registration.token.encode()).hexdigest()

    try:
        from app.utils.token_cipher import TokenCipher

        cipher = TokenCipher.get_instance()

        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    INSERT INTO device_push_tokens
                        (user_id, token_hash, token_encrypted, platform,
                         bundle_id, apns_environment, app_version,
                         os_version, device_model, is_active, last_seen_at)
                    VALUES
                        (:user_id, :token_hash, :token_encrypted, :platform,
                         :bundle_id, :apns_environment, :app_version,
                         :os_version, :device_model, TRUE, NOW())
                    ON CONFLICT (user_id, token_hash) DO UPDATE SET
                        token_encrypted = EXCLUDED.token_encrypted,
                        is_active = TRUE,
                        last_seen_at = NOW(),
                        app_version = EXCLUDED.app_version,
                        os_version = EXCLUDED.os_version,
                        device_model = EXCLUDED.device_model,
                        invalidated_at = NULL,
                        invalid_reason = NULL,
                        updated_at = NOW()
                    RETURNING id
                """),
                {
                    "user_id": user_id,
                    "token_hash": token_hash,
                    "token_encrypted": cipher.encrypt(registration.token),
                    "platform": registration.platform,
                    "bundle_id": registration.bundle_id,
                    "apns_environment": registration.apns_environment,
                    "app_version": registration.app_version,
                    "os_version": registration.os_version,
                    "device_model": registration.device_model,
                },
            )
            row = result.fetchone()
            token_id = str(row[0]) if row else None

        logger.info(
            f"[DEVICES] APNs token registered user={user_id} "
            f"hash={token_hash[:12]}... env={registration.apns_environment}"
        )

        return {
            "success": True,
            "token_id": token_id,
            "message": "Token registered",
        }

    except Exception as e:
        logger.error(f"[DEVICES] APNs token registration failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/devices/apns-token/{token_hash}")
async def deactivate_apns_token(
    token_hash: str,
    user_id: str = Depends(get_user_id),
):
    """Deactivate an APNs device token.

    Uses token_hash (SHA-256 hex digest) as the identifier to avoid
    exposing raw device tokens in URLs.

    Accepts user identity via X-User-Id header (preferred) or user_id query param.
    """
    try:
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    UPDATE device_push_tokens
                    SET is_active = FALSE,
                        invalidated_at = NOW(),
                        invalid_reason = 'client_deregistered',
                        updated_at = NOW()
                    WHERE user_id = :user_id
                      AND token_hash = :token_hash
                      AND is_active = TRUE
                """),
                {"user_id": user_id, "token_hash": token_hash},
            )
            count = result.rowcount or 0

        if count > 0:
            logger.info(
                f"[DEVICES] APNs token deactivated user={user_id} hash={token_hash[:12]}..."
            )
            return {"success": True, "message": "Token deactivated"}
        else:
            return {"success": False, "message": "Token not found or already inactive"}

    except Exception as e:
        logger.error(f"[DEVICES] APNs token deactivation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── Notification Observability ──


@router.get("/notifications/stats")
async def get_notification_stats():
    """Return dispatch counters and system health metrics.

    NOTE: Dispatch counters are process-local (in-memory dict). If the
    reminder worker runs in a separate process, its dispatch counters
    are not reflected here. The DB-backed metrics (due_lag, dead_letter,
    retry) are always accurate regardless of process topology.
    """
    from app.services.notification_orchestrator import get_dispatch_counters

    counters = get_dispatch_counters()

    # DB-backed health metrics
    db_stats = {}
    try:
        async with get_db_session() as db:
            # Due lag: how far behind is the worker?
            result = await db.execute(
                text("""
                SELECT MAX(EXTRACT(EPOCH FROM NOW() - due_at))
                FROM scheduled_reminders
                WHERE status IN ('scheduled', 'retry_wait')
                  AND COALESCE(next_attempt_at, due_at) <= NOW()
            """)
            )
            row = result.fetchone()
            db_stats["due_lag_seconds"] = round(row[0], 1) if row and row[0] else 0

            # Dead letter count
            result = await db.execute(
                text(
                    "SELECT COUNT(*) FROM scheduled_reminders WHERE status = 'dead_letter'"
                )
            )
            db_stats["dead_letter_count"] = result.scalar() or 0

            # Retry queue
            result = await db.execute(
                text(
                    "SELECT COUNT(*) FROM scheduled_reminders WHERE status = 'retry_wait'"
                )
            )
            db_stats["retry_count"] = result.scalar() or 0
    except Exception as e:
        db_stats["error"] = str(e)

    return {
        "counters": counters,
        "system": db_stats,
    }


# ── Notification Status Endpoints ──


@router.get("/devices/notifications/pending")
async def get_pending_notifications(user_id: str = Depends(get_user_id)):
    """Fetch all undelivered notifications for a user."""
    service = get_notification_service()
    notifications = await service.get_pending_notifications(user_id)

    return {
        "user_id": user_id,
        "count": len(notifications),
        "notifications": notifications,
    }


@router.post("/devices/notifications/{notification_id}/delivered")
async def mark_notification_delivered(
    notification_id: str,
    user_id: str = Depends(get_user_id),
):
    """Mark a notification as delivered. Idempotent."""
    service = get_notification_service()
    await service.mark_delivered(notification_id, user_id=user_id)
    return {"success": True, "notification_id": notification_id}


@router.post("/devices/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    user_id: str = Depends(get_user_id),
):
    """Mark a notification as read. Idempotent."""
    service = get_notification_service()
    await service.mark_read(notification_id, user_id=user_id)
    return {"success": True, "notification_id": notification_id}


# ── Dead-Letter Endpoints ──


@router.get("/notifications/dead-letter")
async def list_dead_letter_reminders(user_id: str = Depends(get_user_id)):
    """List dead-lettered reminders for triage."""
    try:
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT id, title, body, due_at, priority, attempt_count,
                           max_attempts, last_error, created_at, updated_at
                    FROM scheduled_reminders
                    WHERE user_id = :user_id AND status = 'dead_letter'
                    ORDER BY updated_at DESC
                    LIMIT 50
                """),
                {"user_id": user_id},
            )
            rows = result.mappings().all()
            reminders = []
            for row in rows:
                reminders.append(
                    {
                        "id": str(row["id"]),
                        "title": row["title"],
                        "body": row["body"],
                        "due_at": row["due_at"].isoformat() if row["due_at"] else None,
                        "priority": row["priority"],
                        "attempt_count": row["attempt_count"],
                        "max_attempts": row["max_attempts"],
                        "last_error": row["last_error"],
                        "created_at": row["created_at"].isoformat()
                        if row["created_at"]
                        else None,
                        "updated_at": row["updated_at"].isoformat()
                        if row["updated_at"]
                        else None,
                    }
                )
        return {"user_id": user_id, "count": len(reminders), "reminders": reminders}
    except Exception as e:
        logger.error(f"[DEVICES] Dead-letter list failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/notifications/dead-letter/{reminder_id}/requeue")
async def requeue_dead_letter_reminder(
    reminder_id: str,
    user_id: str = Depends(get_user_id),
):
    """Reset a dead-lettered reminder for immediate re-delivery."""
    try:
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    UPDATE scheduled_reminders
                    SET status = 'scheduled',
                        attempt_count = 0,
                        due_at = NOW(),
                        lock_owner = NULL,
                        lock_expires_at = NULL,
                        next_attempt_at = NULL,
                        last_error = NULL,
                        updated_at = NOW()
                    WHERE id = CAST(:reminder_id AS uuid)
                      AND user_id = :user_id
                      AND status = 'dead_letter'
                """),
                {"reminder_id": reminder_id, "user_id": user_id},
            )
            updated = result.rowcount or 0

        if updated > 0:
            logger.info(f"[DEVICES] Requeued dead-letter reminder {reminder_id}")
            return {"success": True, "message": "Reminder requeued for delivery"}
        else:
            return {
                "success": False,
                "message": "Reminder not found or not dead-lettered",
            }
    except Exception as e:
        logger.error(f"[DEVICES] Dead-letter requeue failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
