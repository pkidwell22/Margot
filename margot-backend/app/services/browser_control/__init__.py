"""
Browser Control Service

Manages connection to user's Chrome browser via Chrome DevTools Protocol (CDP).
Browser execution is handled by BrowserUseAgent (app/services/browser/agent.py).
Recording infrastructure is present but intentionally non-functional after BAR-005
(depends on deleted playwright_client.py).

Only the Chrome instance launched with --remote-debugging-port is controllable.
"""

from .connection import (
    check_chrome_connection,
    get_open_tabs,
    get_active_tab,
    get_connection_status,
    CDP_PORT,
    CDP_URL,
)

__all__ = [
    "check_chrome_connection",
    "get_open_tabs",
    "get_active_tab",
    "get_connection_status",
    "CDP_PORT",
    "CDP_URL",
]
