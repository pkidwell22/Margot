"""Device registration router for iOS push notifications."""
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory storage for device tokens (in production, use database)
_device_registry: dict[str, dict] = {}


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
    """
    Register a device for push notifications.

    This endpoint receives device tokens from iOS apps and stores them
    for sending push notifications.
    """
    try:
        # Create device entry
        device_id = f"{registration.user_id}:{registration.platform}:{registration.device_token[:16]}"

        _device_registry[device_id] = {
            "device_token": registration.device_token,
            "user_id": registration.user_id,
            "platform": registration.platform,
            "app_version": registration.app_version,
            "registered_at": datetime.utcnow().isoformat(),
            "last_seen": datetime.utcnow().isoformat()
        }

        logger.info(f"[DEVICES] Registered device for user {registration.user_id} (platform: {registration.platform})")
        logger.debug(f"[DEVICES] Token: {registration.device_token[:20]}...")

        return DeviceRegistrationResponse(
            success=True,
            message="Device registered successfully",
            device_id=device_id
        )

    except Exception as e:
        logger.error(f"[DEVICES] Registration failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/devices/{device_token}")
async def unregister_device(device_token: str):
    """
    Unregister a device from push notifications.
    """
    # Find and remove device by token
    to_remove = []
    for device_id, device in _device_registry.items():
        if device["device_token"] == device_token:
            to_remove.append(device_id)

    for device_id in to_remove:
        del _device_registry[device_id]
        logger.info(f"[DEVICES] Unregistered device: {device_id}")

    if to_remove:
        return {"success": True, "message": f"Removed {len(to_remove)} device(s)"}
    else:
        return {"success": False, "message": "Device not found"}


@router.get("/devices/user/{user_id}")
async def get_user_devices(user_id: str):
    """
    Get all registered devices for a user.
    """
    user_devices = [
        {
            "device_id": device_id,
            "platform": device["platform"],
            "app_version": device["app_version"],
            "registered_at": device["registered_at"],
            "last_seen": device["last_seen"]
        }
        for device_id, device in _device_registry.items()
        if device["user_id"] == user_id
    ]

    return {
        "user_id": user_id,
        "device_count": len(user_devices),
        "devices": user_devices
    }


def get_device_tokens_for_user(user_id: str) -> list[str]:
    """
    Get all device tokens for a user (for sending push notifications).

    This function is used internally by the notification service.
    """
    return [
        device["device_token"]
        for device in _device_registry.values()
        if device["user_id"] == user_id
    ]
