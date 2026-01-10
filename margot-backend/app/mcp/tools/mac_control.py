"""
Mac control tool for the Coordinator.

Provides the ability to control the user's Mac through screen capture
and mouse/keyboard automation using Claude Computer Use for vision.
"""

import logging
from typing import Optional, Callable

from app.services.mac_control.agent import MacAgent

logger = logging.getLogger(__name__)

# Tool schema for Coordinator
MAC_CONTROL_TOOL = {
    "type": "function",
    "function": {
        "name": "mac_control",
        "description": """Control native Mac applications (Finder, Messages, System Preferences, etc.).

USE THIS WHEN:
- Task requires native Mac apps (not websites)
- Sending texts via Messages app
- File operations in Finder
- System Preferences changes
- Desktop apps like Figma, Slack, etc.

DO NOT USE WHEN:
- Task involves websites (use browser_* tools instead)
- An API tool exists (use gmail_send instead of typing in Gmail)
- Task is purely informational (use web_search)

EXAMPLES:
- "Open Calculator and compute 15% tip" → Use mac_control
- "Send a text to John" → Use mac_control (Messages app)
- "Open Netflix and play a show" → Use browser_* tools (website)
- "Send an email" → Use gmail_send (API exists)""",
        "parameters": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "Natural language description of what to do. Be specific about the goal."
                },
                "max_steps": {
                    "type": "integer",
                    "description": "Maximum number of steps to take (default 30)",
                    "default": 30
                }
            },
            "required": ["task"]
        }
    }
}


async def handle_mac_control(
    task: str,
    max_steps: int = 30,
    on_step: Optional[Callable] = None,
    on_screenshot: Optional[Callable] = None
) -> dict:
    """
    Handle mac control tool call from Coordinator.

    Args:
        task: What to do
        max_steps: Maximum number of steps
        on_step: Callback for step updates
        on_screenshot: Callback for screenshot updates

    Returns:
        Result dict with success status and outcome
    """
    logger.info(f"[MAC] Executing task: {task}")

    agent = MacAgent(max_steps=max_steps)

    result = await agent.run(
        task=task,
        on_step=on_step,
        on_screenshot=on_screenshot
    )

    logger.info(f"[MAC] Task result: success={result['success']}, steps={result['steps']}")
    return result


def get_mac_control_tool_definition() -> dict:
    """Get the tool definition for mac control."""
    return MAC_CONTROL_TOOL
