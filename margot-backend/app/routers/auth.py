"""
Authentication API endpoints

Handles Google OAuth flow for Margot.
"""

import logging
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from app.services.google_oauth import get_oauth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/google/start")
async def start_google_oauth():
    """
    Start Google OAuth flow.

    This will:
    1. Start a temporary HTTP server on localhost
    2. Open your browser to Google consent screen
    3. Wait for authorization
    4. Automatically receive callback
    5. Save tokens to Keychain

    Returns:
        Success status and message
    """
    try:
        oauth_service = get_oauth_service()

        logger.info("Starting Google OAuth authentication...")
        success = await oauth_service.authenticate()

        if success:
            return {
                "success": True,
                "message": "Authentication successful! You can now use Google Cloud features."
            }
        else:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": "Authentication failed or timed out. Please try again."
                }
            )

    except Exception as e:
        logger.error(f"Authentication error: {e}")
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": str(e)
            }
        )


@router.get("/google/status")
async def google_auth_status():
    """Check if user is authenticated with Google"""
    oauth_service = get_oauth_service()

    return {
        "authenticated": oauth_service.is_authenticated(),
        "scopes": oauth_service.SCOPES
    }


@router.post("/google/logout")
async def google_logout():
    """Log out and clear stored tokens"""
    oauth_service = get_oauth_service()
    oauth_service.logout()

    return {"success": True, "message": "Logged out successfully"}
