"""
Browser control tool for the Coordinator.

Provides the ability to control the user's Chrome browser through
an observe-act loop using Playwright MCP.
"""

import logging
import re
import shlex
from typing import Optional, Callable, Tuple

from app.services.browser.agent import BrowserUseAgent, classify_browser_use_failure
from app.services.browser_control.failure_taxonomy import emit_failure_telemetry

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
                    "description": "What to accomplish in the browser. Be specific about the goal.",
                },
                "resume_path": {
                    "type": "string",
                    "description": "Path to resume file for job applications (e.g., ~/Desktop/AI Docs/resume.pdf)",
                },
                "target_count": {
                    "type": "integer",
                    "description": "Number of jobs to apply to (for job application tasks)",
                    "default": 1,
                },
                "user_name": {
                    "type": "string",
                    "description": "User's name for cover letter signatures",
                },
                "max_steps": {
                    "type": "integer",
                    "description": "Maximum number of actions to take (default 75 for long tasks)",
                    "default": 75,
                },
            },
            "required": ["task"],
        },
    },
}


async def handle_browser_control(
    task: str,
    max_steps: int = 75,
    resume_path: Optional[str] = None,
    target_count: int = 1,
    user_name: Optional[str] = None,
    user_id: Optional[str] = None,
    connection_id: Optional[str] = None,
    on_step: Optional[Callable] = None,
) -> dict:
    """
    Handle browser control tool call from Coordinator.

    Args:
        task: What to do in the browser
        max_steps: Maximum number of steps (default 75 for long tasks)
        resume_path: Path to resume file for job applications
        target_count: Number of jobs to apply to
        user_name: User's name for cover letter signatures
        user_id: Current user ID (for Google Cloud API routing)
        connection_id: Optional explicit Google Cloud connection
        on_step: Callback for step updates

    Returns:
        Result dict with success status and outcome
    """
    raw_task = (task or "").strip()
    raw_task_lower = raw_task.lower()
    browser_mode_requested = "[browser control mode]" in raw_task_lower
    stripped_task = re.sub(
        r"^\[BROWSER CONTROL MODE\]\s*", "", raw_task, flags=re.IGNORECASE
    ).strip()

    start_match = re.match(r"^start recording\b", stripped_task, flags=re.IGNORECASE)
    stop_match = re.match(r"^stop recording$", stripped_task, flags=re.IGNORECASE)

    if start_match:
        # Delegate to recording service (backward-compat chat-message path)
        from app.services.browser_control.recording_service import (
            service_start_recording,
        )

        flow_name, skill_name, start_url = _parse_start_recording_args(stripped_task)
        return await service_start_recording(
            flow_name=flow_name,
            skill_name=str(skill_name or ""),
            target_url=start_url,
        )

    if stop_match:
        # Delegate to recording service (backward-compat chat-message path)
        from app.services.browser_control.recording_service import (
            service_stop_recording,
            service_save_recording,
        )

        result = await service_stop_recording()
        if not result.get("success"):
            return result

        steps = result.get("steps", [])
        if not steps:
            flow_name = result.get("flow_name", "easy_apply")
            return {
                "success": False,
                "error": "No steps recorded",
                "message": (
                    f"No actions were captured for flow '{flow_name}'. "
                    "Interact with the page after start (click/type/select), "
                    "then stop recording."
                ),
            }

        # Chat-message path auto-saves (REST path uses separate /save)
        save_result = await service_save_recording(
            session_id=result.get("session_id"),
            steps=steps,
            anchors=result.get("anchors", []),
            flow_name=result.get("flow_name"),
            skill_name=result.get("skill_name"),
        )

        if not save_result.get("success"):
            return save_result

        return {
            "success": True,
            "message": f"Recording saved: {save_result['flow_name']} ({len(steps)} steps)",
            "flow_name": save_result["flow_name"],
            "steps": len(steps),
            "path": save_result.get("skill_path", ""),
        }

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
        agent = BrowserUseAgent(max_steps=max_steps)
    except Exception as e:
        logger.error(f"[BROWSER] Failed to create browser agent: {e}")
        return {
            "success": False,
            "error": str(e),
            "message": "Browser agent configuration error",
        }

    result = await agent.run(
        task=task,
        on_step=on_step,
        context=context if context else None,
    )

    # LOBSTER2-004: Boundary safety net — ensure every failure has canonical code
    if result.get("success") is False and "failure_code" not in result:
        logger.warning(
            "[BROWSER] Boundary safety net: agent did not classify failure, applying fallback"
        )
        envelope = classify_browser_use_failure(
            [result.get("failure_reason", "")],
            result.get("result"),
        )
        result["failure_code"] = envelope.code.value
        result["failure"] = envelope.to_dict()
        domain = _extract_domain_from_task(task)
        emit_failure_telemetry(envelope, runtime="browser_use", domain=domain)

    logger.info(
        f"[BROWSER] Task result: success={result.get('success')}, completed={result.get('completed')}/{result.get('total')}"
    )
    return result


def _extract_domain_from_task(task: str) -> Optional[str]:
    """Best-effort domain extraction from task text for telemetry."""
    match = re.search(r"https?://([^\s/]+)", task or "")
    if match:
        return match.group(1)
    task_lower = (task or "").lower()
    if "linkedin" in task_lower:
        return "linkedin.com"
    if "drive" in task_lower or "sheet" in task_lower:
        return "drive.google.com"
    if "pagespeed" in task_lower:
        return "pagespeed.web.dev"
    return None


def _parse_start_recording_args(task: str) -> Tuple[str, Optional[str], Optional[str]]:
    flow_name: Optional[str] = None
    skill_name: Optional[str] = None
    start_url: Optional[str] = None

    tokens = shlex.split(task)
    # tokens: ["start", "recording", ...]
    i = 2
    while i < len(tokens):
        token = tokens[i]
        if token == "--skill" and i + 1 < len(tokens):
            skill_name = tokens[i + 1]
            i += 2
            continue
        if token == "--url" and i + 1 < len(tokens):
            start_url = tokens[i + 1]
            i += 2
            continue
        if token.startswith("--"):
            i += 1
            continue
        if flow_name is None:
            flow_name = token
        i += 1

    return flow_name or "easy_apply", skill_name, start_url


def get_browser_control_tool_definition() -> dict:
    """Get the tool definition for browser control."""
    return BROWSER_CONTROL_TOOL
