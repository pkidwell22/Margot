"""
Browser control tool for the Coordinator.

Provides the ability to control the user's Chrome browser through
an observe-act loop using Playwright MCP.
"""

import logging
from typing import Optional, Callable

from app.services.browser_control.agent import BrowserAgent

logger = logging.getLogger(__name__)

# Tool schema for Coordinator
BROWSER_CONTROL_TOOL = {
    "type": "function",
    "function": {
        "name": "browser_control",
        "description": """Control the web browser to complete a task.

USE THIS WHEN:
- User asks to do something on a website
- User says [BROWSER CONTROL MODE]
- Tasks involving web pages, forms, social media posts, searches
- Multi-step web workflows that need observation between steps

DO NOT USE WHEN:
- Task requires native Mac apps (use mac_control instead)
- An API tool exists for the task (use gmail_send instead of opening Gmail)
- Simple information lookup (use web_search)

The browser agent will:
1. Navigate to the site
2. Handle login if needed
3. Find the right buttons/fields
4. Complete the task step by step
5. Return success/failure

EXAMPLES:
- "Go to linkedin.com and search for 'AI Engineer' jobs" → browser_control
- "Post 'Hello world' on twitter.com" → browser_control
- "Search amazon.com for mechanical keyboards" → browser_control
- "Go to google.com, search for Anthropic, click first result" → browser_control
- "Send an email" → gmail_send (API tool exists)
- "Open Calculator" → mac_control (native Mac app)

IMPORTANT: This controls a real browser. The user will see the actions happening.
Requires Chrome with CDP enabled (user launches with margot-chrome alias).""",
        "parameters": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "What to accomplish in the browser. Be specific about the goal."
                },
                "max_steps": {
                    "type": "integer",
                    "description": "Maximum number of actions to take (default 30)",
                    "default": 30
                }
            },
            "required": ["task"]
        }
    }
}


async def handle_browser_control(
    task: str,
    max_steps: int = 30,
    on_step: Optional[Callable] = None
) -> dict:
    """
    Handle browser control tool call from Coordinator.

    Args:
        task: What to do in the browser
        max_steps: Maximum number of steps
        on_step: Callback for step updates

    Returns:
        Result dict with success status and outcome
    """
    logger.info(f"[BROWSER] Executing task: {task}")

    try:
        agent = BrowserAgent(max_steps=max_steps)
    except ValueError as e:
        logger.error(f"[BROWSER] Failed to create agent: {e}")
        return {
            "success": False,
            "error": str(e),
            "message": "Browser agent configuration error"
        }
    except Exception as e:
        logger.error(f"[BROWSER] Unexpected error creating agent: {e}")
        return {
            "success": False,
            "error": str(e)
        }

    result = await agent.run(
        task=task,
        on_step=on_step
    )

    logger.info(f"[BROWSER] Task result: success={result.get('success')}, steps={result.get('steps')}")
    return result


def get_browser_control_tool_definition() -> dict:
    """Get the tool definition for browser control."""
    return BROWSER_CONTROL_TOOL
