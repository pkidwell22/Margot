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
- Tasks involving web pages, forms, social media posts, job applications
- Multi-step web workflows that need observation between steps

The browser agent has SKILLS for specific sites:
- LinkedIn job search and Easy Apply (handles search button, application modals)
- (more skills can be added)

For job applications, provide:
- resume_path: Path to user's resume (e.g., "~/Desktop/AI Docs/resume.pdf")
- target_count: Number of jobs to apply to (default: 10)

DO NOT USE WHEN:
- Task requires native Mac apps (use mac_control instead)
- An API tool exists for the task (use gmail_send instead of opening Gmail)
- Simple information lookup (use web_search)

The browser agent will:
1. Load domain-specific skill if available
2. Navigate to the site
3. Handle login if needed
4. Find the right buttons/fields
5. Complete the task step by step
6. Return success/failure with progress details

EXAMPLES:
- "Apply for AI engineer jobs on LinkedIn using my resume from ~/Desktop/resume.pdf" → browser_control with resume_path
- "Go to linkedin.com and search for 'AI Engineer' jobs" → browser_control
- "Post 'Hello world' on twitter.com" → browser_control
- "Search amazon.com for mechanical keyboards" → browser_control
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
                "resume_path": {
                    "type": "string",
                    "description": "Path to resume file for job applications (e.g., ~/Desktop/AI Docs/resume.pdf)"
                },
                "target_count": {
                    "type": "integer",
                    "description": "Number of jobs to apply to (for job application tasks)",
                    "default": 1
                },
                "user_name": {
                    "type": "string",
                    "description": "User's name for cover letter signatures"
                },
                "max_steps": {
                    "type": "integer",
                    "description": "Maximum number of actions to take (default 75 for long tasks)",
                    "default": 75
                }
            },
            "required": ["task"]
        }
    }
}


async def handle_browser_control(
    task: str,
    max_steps: int = 75,
    resume_path: Optional[str] = None,
    target_count: int = 1,
    user_name: Optional[str] = None,
    on_step: Optional[Callable] = None
) -> dict:
    """
    Handle browser control tool call from Coordinator.

    Args:
        task: What to do in the browser
        max_steps: Maximum number of steps (default 75 for long tasks)
        resume_path: Path to resume file for job applications
        target_count: Number of jobs to apply to
        user_name: User's name for cover letter signatures
        on_step: Callback for step updates

    Returns:
        Result dict with success status and outcome
    """
    logger.info(f"[BROWSER] Executing task: {task}")
    if resume_path:
        logger.info(f"[BROWSER] Resume path: {resume_path}")
    if target_count != 1:
        logger.info(f"[BROWSER] Target count: {target_count}")

    # Build context for skills framework
    context = {}
    if resume_path:
        context["resume_path"] = resume_path
    # Only pass target_count if explicitly provided (not the default of 1)
    # This allows agent to extract count from task text when not specified
    if target_count and target_count != 1:
        context["target_count"] = target_count
    if user_name:
        context["user_name"] = user_name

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
        on_step=on_step,
        context=context if context else None
    )

    logger.info(f"[BROWSER] Task result: success={result.get('success')}, completed={result.get('completed')}/{result.get('total')}")
    return result


def get_browser_control_tool_definition() -> dict:
    """Get the tool definition for browser control."""
    return BROWSER_CONTROL_TOOL
