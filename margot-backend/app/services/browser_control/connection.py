"""
Chrome DevTools Protocol (CDP) Connection Management

Provides helpers to check if Chrome is running with CDP enabled and get tab info.
Only the Chrome instance launched with --remote-debugging-port=9222 is controllable.
"""

import aiohttp
import logging
from typing import Optional

logger = logging.getLogger(__name__)

CDP_PORT = 9222
CDP_URL = f"http://localhost:{CDP_PORT}"


async def check_chrome_connection() -> Optional[dict]:
    """
    Check if Chrome is running with CDP enabled.

    Returns:
        Browser info dict if connected, None if not available.

    Example response:
        {
            "Browser": "Chrome/120.0.6099.129",
            "Protocol-Version": "1.3",
            "User-Agent": "Mozilla/5.0...",
            "V8-Version": "12.0.267.17",
            "WebKit-Version": "537.36..."
        }
    """
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{CDP_URL}/json/version",
                timeout=aiohttp.ClientTimeout(total=2)
            ) as resp:
                if resp.status == 200:
                    info = await resp.json()
                    logger.info(f"Chrome connected: {info.get('Browser', 'Unknown')}")
                    return info
    except aiohttp.ClientConnectorError:
        logger.debug("Chrome CDP not available - connection refused")
    except aiohttp.ClientError as e:
        logger.debug(f"Chrome CDP not available: {e}")
    except Exception as e:
        logger.warning(f"Unexpected error checking Chrome: {e}")

    return None


async def get_open_tabs() -> list[dict]:
    """
    Get list of open Chrome tabs.

    Returns:
        List of tab info dicts, filtered to actual pages (not extensions, devtools).

    Example tab:
        {
            "description": "",
            "devtoolsFrontendUrl": "/devtools/...",
            "id": "ABC123...",
            "title": "Google",
            "type": "page",
            "url": "https://www.google.com/",
            "webSocketDebuggerUrl": "ws://localhost:9222/devtools/page/ABC123..."
        }
    """
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{CDP_URL}/json/list",
                timeout=aiohttp.ClientTimeout(total=2)
            ) as resp:
                if resp.status == 200:
                    tabs = await resp.json()
                    # Filter to actual pages (not extensions, devtools, service workers, etc.)
                    return [t for t in tabs if t.get("type") == "page"]
    except aiohttp.ClientConnectorError:
        pass
    except Exception as e:
        logger.debug(f"Error getting Chrome tabs: {e}")

    return []


async def get_active_tab() -> Optional[dict]:
    """
    Get the most recently active tab.

    Note: CDP doesn't directly indicate which tab is focused,
    but the first one in the list is typically the most recent.

    Returns:
        Tab info dict or None if no tabs/not connected.
    """
    tabs = await get_open_tabs()
    return tabs[0] if tabs else None


async def get_connection_status() -> dict:
    """
    Get comprehensive connection status for the browser.

    Returns:
        Status dict with connection info, tab count, and active tab.
    """
    connection = await check_chrome_connection()

    if not connection:
        return {
            "connected": False,
            "message": "Chrome not running with CDP enabled",
            "instructions": [
                "Run: margot-chrome (if alias is set up)",
                "Or: /Applications/Google\\ Chrome.app/Contents/MacOS/Google\\ Chrome --remote-debugging-port=9222",
            ],
            "tip": "Add to ~/.zshrc: alias margot-chrome='/Applications/Google\\ Chrome.app/Contents/MacOS/Google\\ Chrome --remote-debugging-port=9222'"
        }

    tabs = await get_open_tabs()
    active_tab = tabs[0] if tabs else None

    return {
        "connected": True,
        "browser": connection.get("Browser", "Chrome"),
        "tabCount": len(tabs),
        "activeTab": {
            "title": active_tab.get("title"),
            "url": active_tab.get("url"),
        } if active_tab else None
    }
