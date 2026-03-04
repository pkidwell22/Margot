"""
Google Cloud Connections API endpoints

Manages multiple OAuth connections per user for Google Cloud services.
"""

import logging
import uuid
import asyncio
import webbrowser
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.google_cloud.connection_manager import get_connection_manager
from app.services.google_cloud.oauth_service import get_oauth_service
from app.models.google_cloud import (
    GoogleCloudConnection,
    ConnectionUpdate,
    ConnectionListResponse,
)
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/google-cloud", tags=["google-cloud"])

_oauth_flow_locks: dict[str, asyncio.Lock] = {}

EMAIL_SLOT_OAUTH_CONFIG = {
    "work": {
        "connection_name": "Margot Work Gmail",
        "connection_type": "marketing",
        "description": "Work Gmail connection",
        "use_secondary_client": False,
    },
    "personal": {
        "connection_name": "Margot Personal Gmail",
        "connection_type": "productivity",
        "description": "Personal Gmail connection",
        "use_secondary_client": True,
    },
}


def _resolve_client_secret_path(
    connection_type: str, use_secondary_client: bool = False
) -> str:
    """Resolve OAuth client secret path for a given connection type."""
    # productivity → Mountain Meadow Systems client
    # marketing/custom → default client unless secondary explicitly requested
    if connection_type == "productivity" and settings.google_client_secret_path_2:
        return settings.google_client_secret_path_2
    if use_secondary_client and settings.google_client_secret_path_2:
        return settings.google_client_secret_path_2
    return settings.google_client_secret_path


def _get_oauth_flow_lock(client_secret_path: str) -> asyncio.Lock:
    """Get per-client-secret lock to prevent overlapping OAuth flows."""
    lock = _oauth_flow_locks.get(client_secret_path)
    if lock is None:
        lock = asyncio.Lock()
        _oauth_flow_locks[client_secret_path] = lock
    return lock


@router.get("/connections", response_model=ConnectionListResponse)
async def list_connections(
    user_id: str = Query(..., description="User ID"),
    active_only: bool = Query(True, description="Only return active connections"),
    db: AsyncSession = Depends(get_db),
):
    """
    List all Google Cloud connections for a user.

    Returns active connections by default, ordered by:
    1. Default connection first
    2. Most recently used
    3. Most recently created
    """
    try:
        connection_manager = get_connection_manager()
        connections = await connection_manager.list_connections(
            db, user_id, active_only
        )

        # Convert dict connections to Pydantic models
        connection_models = []
        for conn in connections:
            connection_models.append(GoogleCloudConnection(**conn))

        return ConnectionListResponse(connections=connection_models)

    except Exception as e:
        logger.error(f"Failed to list connections: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/connections/{connection_id}", response_model=GoogleCloudConnection)
async def get_connection(
    connection_id: uuid.UUID,
    user_id: str = Query(..., description="User ID for authorization"),
    db: AsyncSession = Depends(get_db),
):
    """Get a specific Google Cloud connection."""
    try:
        connection_manager = get_connection_manager()
        connection = await connection_manager.get_connection(db, connection_id, user_id)

        if not connection:
            raise HTTPException(
                status_code=404, detail=f"Connection {connection_id} not found"
            )

        return GoogleCloudConnection(**connection)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get connection: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/connections/oauth/start")
async def start_oauth_flow(
    user_id: str = Query(..., description="User ID"),
    connection_name: str = Body(..., description="Name for the new connection"),
    connection_type: str = Body(
        "custom", description="Type: marketing, productivity, or custom"
    ),
    description: Optional[str] = Body(None, description="Optional description"),
    scopes: Optional[List[str]] = Body(None, description="Optional custom scopes"),
    use_secondary_client: bool = Body(False, description="Use secondary OAuth client"),
    db: AsyncSession = Depends(get_db),
):
    """
    Start OAuth flow for a new Google Cloud connection.

    This will:
    1. Start a temporary HTTP server
    2. Open browser to Google consent screen
    3. Wait for user authorization
    4. Create connection in database
    5. Return connection details

    Args:
        user_id: User identifier
        connection_name: User-defined name for this connection
        connection_type: Type of connection (marketing, productivity, custom)
        description: Optional description
        scopes: Optional custom scopes (uses defaults based on type if not provided)
        use_secondary_client: Use the secondary OAuth client secret

    Returns:
        Connection details after successful authentication
    """
    try:
        client_secret_path = _resolve_client_secret_path(
            connection_type, use_secondary_client
        )

        # Get OAuth service for this client
        oauth_service = get_oauth_service(client_secret_path)
        flow_lock = _get_oauth_flow_lock(client_secret_path)

        async with flow_lock:
            # Clear stale server/state from previous cancelled attempts before starting.
            await oauth_service.cancel_active_flow()

            # Initiate OAuth flow
            flow_result = await oauth_service.initiate_oauth_flow(
                db=db,
                user_id=user_id,
                connection_name=connection_name,
                connection_type=connection_type,
                scopes=scopes,
                description=description,
            )

            logger.info(f"OAuth flow started for user {user_id}")

            # Open browser automatically
            webbrowser.open(flow_result["authorization_url"])

            # Wait for callback (2 minute timeout)
            connection = await oauth_service.wait_for_callback(timeout=120)

            if not connection:
                raise HTTPException(
                    status_code=400,
                    detail="OAuth flow failed, was cancelled, or timed out",
                )

            logger.info(f"OAuth flow completed successfully for {connection['name']}")

            return {
                "success": True,
                "connection": GoogleCloudConnection(**connection),
                "message": f"Successfully connected Google account: {connection['google_email']}",
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"OAuth flow error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/connections/oauth/cancel")
async def cancel_oauth_flow(
    user_id: str = Query(..., description="User ID"),
    connection_type: str = Body(
        "custom", description="Type: marketing, productivity, or custom"
    ),
    use_secondary_client: bool = Body(False, description="Use secondary OAuth client"),
):
    """Cancel any in-progress OAuth flow so users can immediately retry."""
    try:
        client_secret_path = _resolve_client_secret_path(
            connection_type, use_secondary_client
        )
        oauth_service = get_oauth_service(client_secret_path)
        cancelled = await oauth_service.cancel_active_flow()

        logger.info(
            "OAuth cancel requested for user %s (connection_type=%s, cancelled=%s)",
            user_id,
            connection_type,
            cancelled,
        )

        return {
            "success": True,
            "cancelled": cancelled,
            "message": "OAuth flow cancelled" if cancelled else "No active OAuth flow",
        }
    except Exception as e:
        logger.error(f"Failed to cancel OAuth flow: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/connections/oauth/cancel-slot")
async def cancel_oauth_slot_flow(
    user_id: str = Query(..., description="User ID"),
    slot: str = Body(..., embed=True, description="Slot name: work or personal"),
):
    """Cancel in-progress OAuth flow for a specific email slot."""
    normalized_slot = slot.strip().lower()
    slot_config = EMAIL_SLOT_OAUTH_CONFIG.get(normalized_slot)
    if not slot_config:
        raise HTTPException(
            status_code=400, detail="Invalid slot. Expected 'work' or 'personal'."
        )

    try:
        client_secret_path = _resolve_client_secret_path(
            str(slot_config["connection_type"]),
            use_secondary_client=bool(slot_config["use_secondary_client"]),
        )
        oauth_service = get_oauth_service(client_secret_path)
        cancelled = await oauth_service.cancel_active_flow()

        logger.info(
            "OAuth cancel requested for user %s slot=%s (cancelled=%s)",
            user_id,
            normalized_slot,
            cancelled,
        )

        return {
            "success": True,
            "slot": normalized_slot,
            "cancelled": cancelled,
            "message": "OAuth flow cancelled" if cancelled else "No active OAuth flow",
        }
    except Exception as e:
        logger.error(f"Failed to cancel OAuth flow for slot {normalized_slot}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/connections/oauth/reconnect-productivity")
async def reconnect_productivity_oauth(
    user_id: str = Query(..., description="User ID"),
    slot: str = Body(..., embed=True, description="Slot name: work or personal"),
    db: AsyncSession = Depends(get_db),
):
    """
    Reconnect an email slot by purging stale slot connection and launching
    a fresh OAuth browser consent flow.
    """
    normalized_slot = slot.strip().lower()
    slot_config = EMAIL_SLOT_OAUTH_CONFIG.get(normalized_slot)
    if not slot_config:
        raise HTTPException(
            status_code=400, detail="Invalid slot. Expected 'work' or 'personal'."
        )

    connection_name = str(slot_config["connection_name"])
    connection_type = str(slot_config["connection_type"])
    description = str(slot_config["description"])
    use_secondary_client = bool(slot_config["use_secondary_client"])

    try:
        connection_manager = get_connection_manager()
        client_secret_path = _resolve_client_secret_path(
            connection_type, use_secondary_client=use_secondary_client
        )
        oauth_service = get_oauth_service(client_secret_path)
        flow_lock = _get_oauth_flow_lock(client_secret_path)

        async with flow_lock:
            # Ensure stale in-progress flow does not block this reconnect.
            await oauth_service.cancel_active_flow()

            # Purge stale slot records so unique constraints don't block recreate.
            all_connections = await connection_manager.list_connections(
                db, user_id, active_only=False
            )
            stale_slot_connections = [
                conn for conn in all_connections if conn.get("name") == connection_name
            ]
            for stale in stale_slot_connections:
                await connection_manager.purge_connection(db, stale["id"], user_id)

            flow_result = await oauth_service.initiate_oauth_flow(
                db=db,
                user_id=user_id,
                connection_name=connection_name,
                connection_type=connection_type,
                scopes=None,
                description=description,
                replace_existing_email=True,
            )

            webbrowser.open(flow_result["authorization_url"])

            # Wait for callback (2 minute timeout)
            connection = await oauth_service.wait_for_callback(timeout=120)

            if not connection:
                raise HTTPException(
                    status_code=400,
                    detail="OAuth flow failed, was cancelled, or timed out. Select the correct browser and try again.",
                )

            logger.info(
                "Email slot reconnect complete for user %s slot=%s connection=%s type=%s",
                user_id,
                normalized_slot,
                connection["name"],
                connection_type,
            )

            return {
                "success": True,
                "slot": normalized_slot,
                "connection": GoogleCloudConnection(**connection),
                "message": f"Successfully connected {normalized_slot} Gmail: {connection['google_email']}",
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to reconnect productivity OAuth for slot {normalized_slot}: {e}"
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/connections/{connection_id}", response_model=GoogleCloudConnection)
async def update_connection(
    connection_id: uuid.UUID,
    updates: ConnectionUpdate,
    user_id: str = Query(..., description="User ID for authorization"),
    db: AsyncSession = Depends(get_db),
):
    """
    Update connection metadata.

    Allowed updates:
    - name: Change connection name
    - description: Update description
    - is_default: Set as default connection
    - is_active: Activate/deactivate connection
    """
    try:
        connection_manager = get_connection_manager()

        # Update connection
        connection = await connection_manager.update_connection(
            db=db,
            connection_id=connection_id,
            user_id=user_id,
            **updates.dict(exclude_unset=True),
        )

        if not connection:
            raise HTTPException(
                status_code=404, detail=f"Connection {connection_id} not found"
            )

        logger.info(f"Connection {connection_id} updated successfully")

        return GoogleCloudConnection(**connection)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update connection: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/connections/{connection_id}")
async def delete_connection(
    connection_id: uuid.UUID,
    user_id: str = Query(..., description="User ID for authorization"),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete (deactivate) a Google Cloud connection.

    This performs a soft delete by setting is_active=False.
    The connection data is retained for audit purposes.
    """
    try:
        connection_manager = get_connection_manager()
        success = await connection_manager.delete_connection(db, connection_id, user_id)

        if not success:
            raise HTTPException(
                status_code=404, detail=f"Connection {connection_id} not found"
            )

        logger.info(f"Connection {connection_id} deleted successfully")

        return {
            "success": True,
            "message": f"Connection {connection_id} deleted successfully",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete connection: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/connections/{connection_id}/set-default")
async def set_default_connection(
    connection_id: uuid.UUID,
    user_id: str = Query(..., description="User ID for authorization"),
    db: AsyncSession = Depends(get_db),
):
    """
    Set a connection as the default for this user.

    The default connection is used when no connection_id is specified
    in API requests.
    """
    try:
        connection_manager = get_connection_manager()
        connection = await connection_manager.update_connection(
            db=db, connection_id=connection_id, user_id=user_id, is_default=True
        )

        if not connection:
            raise HTTPException(
                status_code=404, detail=f"Connection {connection_id} not found"
            )

        logger.info(f"Connection {connection_id} set as default")

        return {
            "success": True,
            "connection": GoogleCloudConnection(**connection),
            "message": "Default connection updated successfully",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to set default connection: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/connections/default/{user_id}", response_model=GoogleCloudConnection)
async def get_default_connection(user_id: str, db: AsyncSession = Depends(get_db)):
    """Get the default Google Cloud connection for a user."""
    try:
        connection_manager = get_connection_manager()
        connection = await connection_manager.get_default_connection(db, user_id)

        if not connection:
            raise HTTPException(
                status_code=404,
                detail="No default connection found. Please create and authenticate a connection first.",
            )

        return GoogleCloudConnection(**connection)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get default connection: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/connections/{connection_id}/oauth/refresh")
async def refresh_oauth_connection(
    connection_id: uuid.UUID,
    user_id: str = Query(..., description="User ID"),
    db: AsyncSession = Depends(get_db),
):
    """
    Re-authenticate an existing Google Cloud connection.

    This performs a fresh OAuth flow and updates the existing connection
    with new tokens. Use this when authentication has expired or been revoked.

    Args:
        connection_id: UUID of the connection to refresh
        user_id: User identifier

    Returns:
        Updated connection details after successful re-authentication
    """
    try:
        connection_manager = get_connection_manager()

        # Get existing connection to determine type and client
        existing = await connection_manager.get_connection(db, connection_id, user_id)
        if not existing:
            raise HTTPException(
                status_code=404, detail=f"Connection {connection_id} not found"
            )

        connection_type = existing["connection_type"]

        # Select OAuth client secret path based on connection type
        if connection_type == "productivity" and settings.google_client_secret_path_2:
            client_secret_path = settings.google_client_secret_path_2
        else:
            client_secret_path = settings.google_client_secret_path

        # Get OAuth service for this client
        oauth_service = get_oauth_service(client_secret_path)

        # Initiate OAuth flow for refresh
        flow_result = await oauth_service.initiate_oauth_flow(
            db=db,
            user_id=user_id,
            connection_name=existing["name"],
            connection_type=connection_type,
            scopes=existing.get("scopes"),
            description=existing.get("description"),
        )

        logger.info(f"OAuth refresh flow started for connection {connection_id}")

        # Open browser automatically
        webbrowser.open(flow_result["authorization_url"])

        # Wait for callback (2 minute timeout)
        new_connection = await oauth_service.wait_for_callback(timeout=120)

        if not new_connection:
            raise HTTPException(
                status_code=400, detail="OAuth refresh flow failed or timed out"
            )

        # Delete the newly created connection (we just want the tokens)
        await connection_manager.delete_connection(db, new_connection["id"], user_id)

        # Update the original connection with new refresh token
        # We need to get the refresh token from the new connection before deleting
        # Actually, let's just return the new connection since it has fresh tokens
        # and deactivate the old one

        # Reactivate the new connection and copy over settings from old
        await connection_manager.update_connection(
            db=db,
            connection_id=new_connection["id"],
            user_id=user_id,
            is_active=True,
            is_default=existing.get("is_default", False),
        )

        # Deactivate the old connection
        await connection_manager.update_connection(
            db=db, connection_id=connection_id, user_id=user_id, is_active=False
        )

        logger.info(
            f"OAuth refresh completed for connection {connection_id} -> {new_connection['id']}"
        )

        return {
            "success": True,
            "connection": GoogleCloudConnection(**new_connection),
            "old_connection_id": str(connection_id),
            "message": f"Successfully re-authenticated: {new_connection['google_email']}",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"OAuth refresh error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status")
async def connection_system_status(
    user_id: str = Query(..., description="User ID"), db: AsyncSession = Depends(get_db)
):
    """
    Get status of Google Cloud connection system for a user.

    Returns:
    - Total connections
    - Active connections
    - Default connection info
    - Available connection types
    """
    try:
        connection_manager = get_connection_manager()

        # Get all connections
        all_connections = await connection_manager.list_connections(
            db, user_id, active_only=False
        )
        active_connections = [c for c in all_connections if c["is_active"]]
        default_connection = next(
            (c for c in active_connections if c["is_default"]), None
        )

        return {
            "user_id": user_id,
            "total_connections": len(all_connections),
            "active_connections": len(active_connections),
            "has_default": default_connection is not None,
            "default_connection": {
                "id": default_connection["id"],
                "name": default_connection["name"],
                "type": default_connection["connection_type"],
                "email": default_connection["google_email"],
            }
            if default_connection
            else None,
            "available_types": ["marketing", "productivity", "custom"],
            "encryption_enabled": True,
        }

    except Exception as e:
        logger.error(f"Failed to get system status: {e}")
        raise HTTPException(status_code=500, detail=str(e))
