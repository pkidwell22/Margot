"""Device registration router for iOS push notifications."""
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services.notification_service import get_notification_service

logger = logging.getLogger(__name__)

router = APIRouter()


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


@router.post("/devices/register", response_model=DeviceRegistrationResponse)
async def register_device(registration: DeviceRegistration):
    """Register a device for push notifications (DB-backed)."""
    try:
        service = get_notification_service()
        device_id = await service.register_device(
            user_id=registration.user_id,
            device_token=registration.device_token,
            platform=registration.platform,
            app_version=registration.app_version,
        )

        logger.info(f"[DEVICES] Registered device for user {registration.user_id} (platform: {registration.platform})")

        return DeviceRegistrationResponse(
            success=True,
            message="Device registered successfully",
            device_id=device_id,
        )
    except Exception as e:
        logger.error(f"[DEVICES] Registration failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/devices/{device_token}")
async def unregister_device(device_token: str):
    """Unregister a device from push notifications."""
    service = get_notification_service()
    count = await service.unregister_device(device_token)

    if count > 0:
        return {"success": True, "message": f"Deactivated {count} device(s)"}
    else:
        return {"success": False, "message": "Device not found"}


@router.get("/devices/user/{user_id}")
async def get_user_devices(user_id: str):
    """Get all registered devices for a user."""
    service = get_notification_service()
    devices = await service.get_user_devices(user_id)

    return {
        "user_id": user_id,
        "device_count": len(devices),
        "devices": devices,
    }


# ── Notification Status Endpoints ──

@router.get("/devices/notifications/pending/{user_id}")
async def get_pending_notifications(user_id: str):
    """Fetch all undelivered notifications for a user."""
    service = get_notification_service()
    notifications = await service.get_pending_notifications(user_id)

    return {
        "user_id": user_id,
        "count": len(notifications),
        "notifications": notifications,
    }


@router.post("/devices/notifications/{notification_id}/delivered")
async def mark_notification_delivered(notification_id: str):
    """Mark a notification as delivered. Idempotent."""
    service = get_notification_service()
    await service.mark_delivered(notification_id)
    return {"success": True, "notification_id": notification_id}


@router.post("/devices/notifications/{notification_id}/read")
async def mark_notification_read(notification_id: str):
    """Mark a notification as read. Idempotent."""
    service = get_notification_service()
    await service.mark_read(notification_id)
    return {"success": True, "notification_id": notification_id}
