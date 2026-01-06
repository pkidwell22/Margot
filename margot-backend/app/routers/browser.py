"""Browser control endpoints."""

from fastapi import APIRouter
from app.services.browser_control.connection import get_connection_status, get_open_tabs

router = APIRouter(prefix="/browser", tags=["browser"])


@router.get("/status")
async def browser_status():
    """
    Check if Chrome is connected and ready for browser automation.

    Returns connection status, browser version, and tab info.

    Usage:
        GET /api/browser/status

    Response (connected):
        {
            "connected": true,
            "browser": "Chrome/120.0.6099.129",
            "tabCount": 3,
            "activeTab": {"title": "Google", "url": "https://www.google.com/"}
        }

    Response (not connected):
        {
            "connected": false,
            "message": "Chrome not running with CDP enabled",
            "instructions": ["Run: margot-chrome (if alias is set up)", ...],
            "tip": "Add to ~/.zshrc: alias margot-chrome='...'"
        }
    """
    return await get_connection_status()


@router.get("/tabs")
async def browser_tabs():
    """
    Get list of open Chrome tabs.

    Returns:
        List of tab objects with title, url, and id.
    """
    tabs = await get_open_tabs()
    return {
        "tabs": [
            {
                "id": tab.get("id"),
                "title": tab.get("title"),
                "url": tab.get("url"),
            }
            for tab in tabs
        ]
    }
