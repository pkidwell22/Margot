"""
Browser Control Service

Manages connection to user's Chrome browser via Chrome DevTools Protocol (CDP)
and provides an agentic browser control system with observe-act loop.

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
from .agent import BrowserAgent, browser_control

__all__ = [
    # Connection
    "check_chrome_connection",
    "get_open_tabs",
    "get_active_tab",
    "get_connection_status",
    "CDP_PORT",
    "CDP_URL",
    # Agent
    "BrowserAgent",
    "browser_control",
]
