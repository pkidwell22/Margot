"""
Browser control tool for the Coordinator.

Provides the ability to control the user's Chrome browser through
an observe-act loop using Playwright MCP.
"""

import logging
import re
import shlex
from pathlib import Path
from typing import Optional, Callable, Tuple

from app.services.browser_v2.agent import BrowserAgentV2
from app.services.browser_control.agent import BrowserAgent as RalphBrowserAgent
from app.mcp.playwright_client import get_playwright_client
from app.services.browser_control.recording import (
    start_recording,
    stop_recording_any_tab,
    open_new_tab_for_recording,
    build_script_from_events,
    infer_anchors,
)
from app.services.browser_control.skills.recorded_flows import upsert_recorded_flow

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
        on_step: Callback for step updates

    Returns:
        Result dict with success status and outcome
    """
    raw_task = (task or "").strip()
    stripped_task = re.sub(
        r"^\[BROWSER CONTROL MODE\]\s*", "", raw_task, flags=re.IGNORECASE
    ).strip()

    start_match = re.match(r"^start recording\b", stripped_task, flags=re.IGNORECASE)
    stop_match = re.match(r"^stop recording$", stripped_task, flags=re.IGNORECASE)

    if start_match:
        flow_name, skill_name, start_url = _parse_start_recording_args(stripped_task)
        try:
            client = await get_playwright_client(use_cdp=True)
            open_result = None
            retry_url = start_url
            if not retry_url and skill_name:
                retry_url = _get_skill_start_url(skill_name)
            if start_url:
                open_result = await open_new_tab_for_recording(client, start_url)
                if not open_result.get("success"):
                    return {
                        "success": False,
                        "error": open_result.get("error", "open_tab_failed"),
                        "message": f"Failed to open recording tab ({open_result.get('error', 'open_tab_failed')})",
                    }
            result = await start_recording(client, flow_name, skill_name=skill_name)
            if (
                not result.get("success")
                and result.get("error") == "unscriptable_context"
                and retry_url
            ):
                logger.info(
                    "[BROWSER] Unscriptable current tab; navigating to start URL and retrying recording"
                )
                try:
                    await client.call_tool("browser_navigate", {"url": retry_url})
                except Exception as exc:
                    logger.warning(
                        f"[BROWSER] Failed to navigate to start URL after unscriptable context: {exc}"
                    )
                result = await start_recording(client, flow_name, skill_name=skill_name)
        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
                "message": "Failed to start recording",
            }
        if not result.get("success"):
            error = result.get("error", "unknown")
            if error == "unscriptable_context":
                return {
                    "success": False,
                    "error": error,
                    "message": (
                        "Failed to start recording (unscriptable_context). "
                        "Open a normal webpage first (not chrome:// or about:blank), "
                        "or pass --url (or a skill with browser.start_url) to start on a target page."
                    ),
                }
            return {
                "success": False,
                "error": error,
                "message": f"Failed to start recording ({error})",
            }
        message = f"Recording started: {flow_name}"
        if start_url:
            message += f" (opened {start_url})"
            if open_result and open_result.get("attached_to_current"):
                message += " [attached to current tab]"
        return {"success": True, "message": message}

    if stop_match:
        try:
            client = await get_playwright_client(use_cdp=True)
            result = await stop_recording_any_tab(client)
        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
                "message": "Failed to stop recording",
            }
        if not result.get("success"):
            error = result.get("error", "unknown")
            return {
                "success": False,
                "error": error,
                "message": f"Failed to stop recording ({error})",
            }

        events = result.get("events", [])
        steps = build_script_from_events(events)
        flow_name = result.get("flow_name") or "easy_apply"
        if not steps:
            return {
                "success": False,
                "error": "No steps recorded",
                "message": (
                    f"No actions were captured for flow '{flow_name}'. "
                    "Interact with the page after start (click/type/select), "
                    "then stop recording."
                ),
            }

        anchors = infer_anchors(steps)
        skill_name = result.get("skill_name")
        skill_path = _get_skill_recording_path(skill_name) if skill_name else None
        path = upsert_recorded_flow(flow_name, anchors, steps, skill_path=skill_path)

        return {
            "success": True,
            "message": f"Recording saved: {flow_name} ({len(steps)} steps)",
            "flow_name": flow_name,
            "steps": len(steps),
            "path": str(path),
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

    task_lower = task.lower()
    is_linkedin_task = "linkedin" in task_lower or "linkedin.com" in task_lower
    is_google_drive_sheets_task = (
        "drive.google.com" in task_lower
        or "docs.google.com" in task_lower
        or "google-drive-sheets" in task_lower
        or (
            "google" in task_lower
            and ("sheet" in task_lower or "spreadsheet" in task_lower)
        )
    )
    use_ralph = is_linkedin_task or is_google_drive_sheets_task
    if use_ralph:
        route_label = "LinkedIn" if is_linkedin_task else "Google Drive/Sheets"
        logger.info(f"[BROWSER] Routing {route_label} task to Ralph loop agent")

    try:
        if use_ralph:
            agent = RalphBrowserAgent(max_steps=max_steps)
        else:
            agent = BrowserAgentV2(max_steps=max_steps)
    except Exception as e:
        agent_label = "Ralph browser agent" if use_ralph else "v2 browser agent"
        logger.error(f"[BROWSER] Failed to create {agent_label}: {e}")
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

    logger.info(
        f"[BROWSER] Task result: success={result.get('success')}, completed={result.get('completed')}/{result.get('total')}"
    )
    return result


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


def _get_skill_start_url(skill_name: str) -> Optional[str]:
    if not skill_name:
        return None
    try:
        from app.services.skills_manager import get_skills_manager

        manager = get_skills_manager()
        for name_variant in [
            skill_name,
            skill_name.replace("_", "-"),
            skill_name.replace("-", "_"),
        ]:
            metadata = manager.get_skill(name_variant)
            if not metadata:
                continue
            browser_meta = metadata.browser or {}
            if isinstance(browser_meta, dict):
                start_url = browser_meta.get("start_url")
                if start_url:
                    return start_url
                start_urls = browser_meta.get("start_urls")
                if isinstance(start_urls, list) and start_urls:
                    return start_urls[0]
    except Exception as exc:
        logger.warning(f"[BROWSER] Failed to resolve start_url for {skill_name}: {exc}")
    return None


def _get_skill_recording_path(skill_name: str) -> Optional[Path]:
    """Resolve target skill file path for recorded flow upserts."""
    if not skill_name:
        return None
    try:
        from app.services.skills_manager import get_skills_manager

        manager = get_skills_manager()
        for name_variant in [
            skill_name,
            skill_name.replace("_", "-"),
            skill_name.replace("-", "_"),
        ]:
            metadata = manager.get_skill(name_variant)
            if metadata and metadata.path:
                skill_md = metadata.path / "SKILL.md"
                if skill_md.exists():
                    return skill_md
    except Exception as exc:
        logger.warning(
            f"[BROWSER] Failed to resolve recording path for skill '{skill_name}': {exc}"
        )

    # Legacy fallback for browser_control skills directory
    legacy_name = skill_name.replace("-", "_")
    legacy_path = (
        Path(__file__).resolve().parents[2]
        / "services"
        / "browser_control"
        / "skills"
        / f"{legacy_name}.md"
    )
    if legacy_path.exists():
        return legacy_path
    return None


def get_browser_control_tool_definition() -> dict:
    """Get the tool definition for browser control."""
    return BROWSER_CONTROL_TOOL
