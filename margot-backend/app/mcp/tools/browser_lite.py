"""
Browser Lite tool definitions for the Coordinator.

Always-available lightweight browser tools (navigate, snapshot, click, type,
press key, wait). These are registered in the tool cache unconditionally;
Chrome connectivity is checked at execution time by the existing browser_*
dispatch handler in chat.py.
"""

BROWSER_LITE_TOOLS: list[dict] = [
    # Navigation
    {
        "type": "function",
        "function": {
            "name": "browser_navigate",
            "description": (
                "Navigate the browser to a URL. Use when you have a specific URL to visit. "
                "After navigating, use browser_snapshot to read the page content.\n\n"
                "USE THIS (not search_web) when:\n"
                "- You have a specific URL to visit\n"
                "- You need the full rendered content of a page\n\n"
                "USE search_web INSTEAD when:\n"
                "- You need to discover/find information across multiple sources\n"
                "- You don't know the specific URL yet"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "URL to navigate to (e.g., 'https://example.com')",
                    }
                },
                "required": ["url"],
            },
        },
    },
    # Observation
    {
        "type": "function",
        "function": {
            "name": "browser_snapshot",
            "description": (
                "Get the current page's accessibility tree. Returns structured content "
                "of the page including text, links, buttons, and form elements with "
                "reference IDs. Use after browser_navigate to read page content. "
                "Use the ref IDs from the snapshot with browser_click or browser_type."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    # Click
    {
        "type": "function",
        "function": {
            "name": "browser_click",
            "description": (
                "Click on an element on the page. Target by text content, CSS selector, "
                "or accessibility reference ID from browser_snapshot."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "element": {
                        "type": "string",
                        "description": (
                            "Element to click - can be text content (e.g., 'Sign In'), "
                            "CSS selector (e.g., '#submit-btn'), or ref from snapshot"
                        ),
                    },
                    "ref": {
                        "type": "string",
                        "description": "Reference ID from browser_snapshot accessibility tree",
                    },
                },
                "required": [],
            },
        },
    },
    # Type
    {
        "type": "function",
        "function": {
            "name": "browser_type",
            "description": "Type text into an input field. First click on the field or specify it by ref.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Text to type"},
                    "element": {
                        "type": "string",
                        "description": "Element to type into (text, selector, or ref)",
                    },
                    "ref": {
                        "type": "string",
                        "description": "Reference ID from browser_snapshot",
                    },
                    "submit": {
                        "type": "boolean",
                        "description": "Press Enter after typing",
                        "default": False,
                    },
                },
                "required": ["text"],
            },
        },
    },
    # Press Key
    {
        "type": "function",
        "function": {
            "name": "browser_press_key",
            "description": "Press a keyboard key. Use for Enter, Escape, Tab, Arrow keys, etc.",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {
                        "type": "string",
                        "description": "Key to press (e.g., 'Enter', 'Escape', 'Tab', 'ArrowDown')",
                    }
                },
                "required": ["key"],
            },
        },
    },
    # Wait
    {
        "type": "function",
        "function": {
            "name": "browser_wait_for",
            "description": "Wait for an element or text to appear on the page.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Text to wait for"},
                    "selector": {
                        "type": "string",
                        "description": "CSS selector to wait for",
                    },
                    "timeout": {
                        "type": "integer",
                        "description": "Timeout in milliseconds (default 30000)",
                        "default": 30000,
                    },
                },
                "required": [],
            },
        },
    },
]


def get_browser_lite_tools() -> list[dict]:
    """Return Browser Lite tool definitions.

    These are always included in the coordinator's tool cache.
    Chrome connectivity is checked at execution time, not registration time.
    """
    return list(BROWSER_LITE_TOOLS)
