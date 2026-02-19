"""
Browser control tool for the Coordinator.

Provides the ability to control the user's Chrome browser through
an observe-act loop using Playwright MCP.
"""

import logging
import re
import shlex
import json
from datetime import date
from pathlib import Path
from typing import Optional, Callable, Tuple, Dict, Any, List
from urllib.parse import urlparse

from app.services.browser_v2.agent import BrowserAgentV2
from app.services.browser_control.agent import BrowserAgent as RalphBrowserAgent
from app.services.browser_control.failure_taxonomy import (
    classify_ralph_failure,
    classify_v2_failure,
    emit_failure_telemetry,
)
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

TEMPLATE_V2_HEADERS = [
    "Task ID",
    "Date Found",
    "Page / URL",
    "Category",
    "Priority",
    "Status",
    "Approval",
    "Summary (Plain English)",
    "Business Impact",
    "Mobile Score",
    "Desktop Score",
    "LCP (s)",
    "TTI (s)",
    "TBT (s)",
    "Primary Bottleneck",
    "Developer Actions",
    "Acceptance Criteria",
    "Owner",
    "Est. Hours",
    "Actual Hours",
    "Notes",
    "Completion Date",
]

MONTH_TO_NUM = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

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
    is_pagespeed_sheet_writeback = _is_pagespeed_sheet_writeback_task(raw_task)

    prewrite_result = await _maybe_run_pagespeed_api_writeback(
        task=raw_task,
        user_id=user_id,
        connection_id=connection_id,
    )
    if prewrite_result.get("applied") and prewrite_result.get("backend_only_completed"):
        logger.info(
            "[BROWSER] Backend-only PageSpeed writeback completed; skipping browser agent"
        )
        return {
            "success": True,
            "completed": 1,
            "total": 1,
            "steps": 0,
            "mode": "api_only",
            "result": prewrite_result.get(
                "result_summary",
                "PageSpeed API analysis and Sheets API writeback completed.",
            ),
            "details": prewrite_result.get("details", []),
        }

    if is_pagespeed_sheet_writeback and not browser_mode_requested:
        return {
            "success": False,
            "error": "api_writeback_failed_no_browser_fallback",
            "message": (
                "Backend PageSpeed->Sheets workflow failed and browser fallback is disabled "
                "unless '[BROWSER CONTROL MODE]' is explicitly requested."
            ),
            "details": prewrite_result.get("details", []),
        }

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
    if prewrite_result.get("applied"):
        context["hybrid_api_writeback"] = True
        for key in ("google_account_email", "sheet_name", "sheet_tab"):
            value = prewrite_result.get(key)
            if value:
                context[key] = value

    task_lower = task.lower()
    is_linkedin_task = "linkedin" in task_lower or "linkedin.com" in task_lower
    is_upwork_task = "upwork.com" in task_lower or (
        "upwork" in task_lower
        and any(keyword in task_lower for keyword in ("job", "apply", "proposal"))
    )
    is_google_drive_sheets_task = (
        "drive.google.com" in task_lower
        or "docs.google.com" in task_lower
        or "google-drive-sheets" in task_lower
        or (
            "google" in task_lower
            and ("sheet" in task_lower or "spreadsheet" in task_lower)
        )
    )
    use_ralph = is_linkedin_task or is_google_drive_sheets_task or is_upwork_task
    if use_ralph:
        if is_linkedin_task:
            route_label = "LinkedIn"
        elif is_google_drive_sheets_task:
            route_label = "Google Drive/Sheets"
        else:
            route_label = "Upwork"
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

    # LOBSTER2-004: Boundary safety net — ensure every failure has canonical code
    if result.get("success") is False and "failure_code" not in result:
        logger.warning(
            "[BROWSER] Boundary safety net: agent did not classify failure, applying fallback"
        )
        if use_ralph:
            envelope = classify_ralph_failure(
                failure_reason=result.get("failure_reason"),
                final_message=result.get("result") or result.get("message"),
                details=result.get("details"),
            )
        else:
            envelope = classify_v2_failure(
                failure_reason_value=result.get("failure_reason"),
                details=result.get("details"),
                message=result.get("result") or result.get("message"),
            )
        result["failure_code"] = envelope.code.value
        result["failure"] = envelope.to_dict()
        runtime = "ralph" if use_ralph else "browser_v2"
        boundary_domain = _extract_domain_from_task(task)
        emit_failure_telemetry(envelope, runtime=runtime, domain=boundary_domain)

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


def _extract_task_field(task: str, label: str) -> str:
    match = re.search(rf"{label}\s*:\s*([^\n]+)", task or "", flags=re.IGNORECASE)
    return match.group(1).strip().strip(".-") if match else ""


def _extract_output_json_path(task: str) -> str:
    match = re.search(
        r"(?:write|save)\s+(?:it|results?|payload)?\s*(?:to)?\s*:\s*(/tmp/[^\s'\"]+\.json)",
        task or "",
        flags=re.IGNORECASE,
    )
    return match.group(1).strip() if match else ""


def _extract_write_range(task: str) -> str:
    match = re.search(
        r"(?:write\s+|range\s*:?\s*)([A-Z]+\d+:[A-Z]+\d+)",
        task or "",
        flags=re.IGNORECASE,
    )
    return match.group(1).upper() if match else "A2:G6"


def _column_to_index(column: str) -> int:
    total = 0
    for char in (column or "").upper():
        if not ("A" <= char <= "Z"):
            raise ValueError(f"Invalid column label: {column}")
        total = total * 26 + (ord(char) - ord("A") + 1)
    return total


def _index_to_column(index: int) -> str:
    if index <= 0:
        raise ValueError("Column index must be positive")
    chars: List[str] = []
    value = index
    while value > 0:
        value, remainder = divmod(value - 1, 26)
        chars.append(chr(ord("A") + remainder))
    return "".join(reversed(chars))


def _expand_range_to_width(cell_range: str, width: int) -> str:
    match = re.match(r"^([A-Z]+)(\d+):([A-Z]+)(\d+)$", (cell_range or "").upper())
    if not match or width <= 0:
        return cell_range

    start_col, start_row, _, end_row = match.groups()
    start_index = _column_to_index(start_col)
    target_end = _index_to_column(start_index + width - 1)
    return f"{start_col}{start_row}:{target_end}{end_row}"


def _extract_urls(task: str) -> List[str]:
    urls = re.findall(r"https?://[^\s)\]]+", task or "")
    deduped: List[str] = []
    seen = set()
    for url in urls:
        normalized = url.rstrip(".,")
        if normalized in seen:
            continue
        deduped.append(normalized)
        seen.add(normalized)
    return deduped


def _is_pagespeed_sheet_writeback_task(task: str) -> bool:
    task_lower = (task or "").lower()
    has_pagespeed = "pagespeed" in task_lower
    has_api = "google api" in task_lower or "pagespeed api" in task_lower
    has_range = bool(re.search(r"a2:[a-z]+\d+", task_lower))
    has_write_intent = "write" in task_lower and has_range
    has_sheet_target = (
        "sheet" in task_lower
        or "spreadsheet" in task_lower
        or "gate depot reports" in task_lower
    )
    return has_pagespeed and has_api and has_write_intent and has_sheet_target


def should_run_pagespeed_sheets_backend_workflow(task: str) -> bool:
    """True when task should run deterministic backend workflow (no browser marker)."""
    task_lower = (task or "").lower()
    return _is_pagespeed_sheet_writeback_task(task) and (
        "[browser control mode]" not in task_lower
    )


async def run_pagespeed_sheets_backend_workflow(
    task: str,
    user_id: Optional[str],
    connection_id: Optional[str],
) -> Dict[str, Any]:
    """Run deterministic PageSpeed->Sheets workflow and return user-ready status text."""
    result = await _maybe_run_pagespeed_api_writeback(
        task=task,
        user_id=user_id,
        connection_id=connection_id,
    )

    if result.get("applied") and result.get("backend_only_completed"):
        return {
            "success": True,
            "content": result.get(
                "result_summary",
                "Backend workflow complete (no browser).",
            ),
            "details": result.get("details", []),
        }

    fail_step = result.get("fail_step", 1)
    reason = (
        result.get("details", [""])[0]
        if isinstance(result.get("details"), list)
        else str(result.get("details") or "")
    ) or "Unknown failure in backend workflow"
    last_success = result.get("last_successful_step", "none")

    return {
        "success": False,
        "content": (
            f"FAIL_AT_STEP {fail_step}: {reason}. Last successful step: {last_success}."
        ),
        "fail_step": fail_step,
        "last_successful_step": last_success,
        "details": result.get("details", []),
    }


class _WorkflowStepError(Exception):
    def __init__(self, step: int, reason: str, last_successful_step: str):
        super().__init__(reason)
        self.step = step
        self.reason = reason
        self.last_successful_step = last_successful_step


def _rows_match_expected(
    expected_rows: List[List[Any]],
    actual_rows: Any,
) -> bool:
    if not isinstance(actual_rows, list):
        return False
    if len(actual_rows) < len(expected_rows):
        return False

    for idx, expected in enumerate(expected_rows):
        actual = actual_rows[idx] if idx < len(actual_rows) else None
        if not isinstance(actual, list):
            return False

        expected_trimmed = _trim_trailing_empty_cells(expected)
        actual_trimmed = _trim_trailing_empty_cells(actual)
        if len(actual_trimmed) < len(expected_trimmed):
            return False

        for cidx, expected_value in enumerate(expected_trimmed):
            actual_value = actual[cidx]
            if _normalize_compare_value(actual_value) != _normalize_compare_value(
                expected_value
            ):
                return False

    return True


def _normalize_compare_value(value: Any) -> str:
    raw = str(value or "")
    normalized = " ".join(raw.replace("\u00a0", " ").split())
    try:
        numeric = float(normalized.replace(",", ""))
        return f"{numeric:.6f}".rstrip("0").rstrip(".")
    except Exception:
        return normalized


def _trim_trailing_empty_cells(row: List[Any]) -> List[Any]:
    trimmed = list(row)
    while trimmed and _normalize_compare_value(trimmed[-1]) == "":
        trimmed.pop()
    return trimmed


def _describe_row_mismatch(expected_rows: List[List[Any]], actual_rows: Any) -> str:
    if not isinstance(actual_rows, list):
        return "actual sheet payload is not a list"
    if len(actual_rows) < len(expected_rows):
        return f"expected {len(expected_rows)} rows, got {len(actual_rows)} rows"

    for idx, expected in enumerate(expected_rows):
        actual = actual_rows[idx] if idx < len(actual_rows) else None
        if not isinstance(actual, list):
            return f"row {idx + 1} is missing or not a list"
        expected_trimmed = _trim_trailing_empty_cells(expected)
        actual_trimmed = _trim_trailing_empty_cells(actual)
        if len(actual_trimmed) < len(expected_trimmed):
            return f"row {idx + 1} has {len(actual_trimmed)} columns but expected at least {len(expected_trimmed)}"

        for cidx, expected_value in enumerate(expected_trimmed):
            actual_value = actual[cidx]
            if _normalize_compare_value(actual_value) != _normalize_compare_value(
                expected_value
            ):
                return (
                    f"row {idx + 1} col {cidx + 1} mismatch: "
                    f"expected={expected_value!r}, actual={actual_value!r}"
                )

    return "unknown mismatch"


def _parse_json_content(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str):
        return {}

    text = raw.strip()
    if not text:
        return {}

    for candidate in (text, text.replace("```json", "").replace("```", "").strip()):
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    first_curly = text.find("{")
    last_curly = text.rfind("}")
    if first_curly != -1 and last_curly > first_curly:
        snippet = text[first_curly : last_curly + 1]
        try:
            parsed = json.loads(snippet)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            return {}

    return {}


def _safe_number(value: Any, digits: int = 2) -> float:
    try:
        return round(float(value), digits)
    except Exception:
        return 0.0


def _collect_key_issues(payload: Dict[str, Any]) -> str:
    labels: List[str] = []

    for side in ("mobile", "desktop"):
        side_payload = payload.get(side, {}) or {}
        for item in side_payload.get("opportunities", [])[:3]:
            title = (item or {}).get("title")
            if title and title not in labels:
                labels.append(str(title))
        for item in side_payload.get("diagnostics", [])[:2]:
            title = (item or {}).get("title")
            if title and title not in labels:
                labels.append(str(title))

    if not labels:
        return "No major optimization opportunities identified"
    return ", ".join(labels[:3])


def _collect_mobile_opportunities(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    mobile = payload.get("mobile", {}) or {}
    opportunities = []
    for item in (mobile.get("opportunities", []) or [])[:5]:
        opportunities.append(
            {
                "id": str((item or {}).get("id", "") or ""),
                "title": str((item or {}).get("title", "") or ""),
                "score": int(_safe_number((item or {}).get("score", 100), digits=0)),
                "display_value": str((item or {}).get("display_value", "") or ""),
            }
        )
    return opportunities


def _collect_mobile_diagnostics(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    mobile = payload.get("mobile", {}) or {}
    diagnostics = []
    for item in (mobile.get("diagnostics", []) or [])[:3]:
        diagnostics.append(
            {
                "id": str((item or {}).get("id", "") or ""),
                "title": str((item or {}).get("title", "") or ""),
            }
        )
    return diagnostics


def _normalize_pagespeed_entry(url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    mobile = payload.get("mobile", {}) or {}
    desktop = payload.get("desktop", {}) or {}

    mobile_perf = (mobile.get("categories", {}) or {}).get("PERFORMANCE", 0)
    desktop_perf = (desktop.get("categories", {}) or {}).get("PERFORMANCE", 0)

    mobile_metrics = mobile.get("metrics", {}) or {}
    desktop_metrics = desktop.get("metrics", {}) or {}

    mobile_lcp = (mobile_metrics.get("largest_contentful_paint") or {}).get("value")
    mobile_cls = (mobile_metrics.get("cumulative_layout_shift") or {}).get("value")
    mobile_tti = (mobile_metrics.get("time_to_interactive") or {}).get("value")
    mobile_tbt = (mobile_metrics.get("total_blocking_time") or {}).get("value")
    desktop_lcp = (desktop_metrics.get("largest_contentful_paint") or {}).get("value")

    return {
        "url": url,
        "mobile_score": int(_safe_number(mobile_perf, digits=0)),
        "desktop_score": int(_safe_number(desktop_perf, digits=0)),
        "mobile_lcp": _safe_number(mobile_lcp),
        "mobile_cls": _safe_number(mobile_cls, digits=3),
        "mobile_tti": _safe_number(mobile_tti),
        "mobile_tbt": _safe_number(mobile_tbt),
        "desktop_lcp": _safe_number(desktop_lcp),
        "key_issues": _collect_key_issues(payload),
        "mobile_opportunities": _collect_mobile_opportunities(payload),
        "mobile_diagnostics": _collect_mobile_diagnostics(payload),
    }


def _page_reference(url: str) -> str:
    try:
        path = (urlparse(url).path or "").strip()
    except Exception:
        path = ""
    if not path or path == "/":
        return "homepage"
    return path


def _choose_primary_issue(entry: Dict[str, Any]) -> Dict[str, str]:
    opportunities = entry.get("mobile_opportunities") or []
    if opportunities:
        first = opportunities[0]
        return {
            "id": str(first.get("id", "") or ""),
            "title": str(first.get("title", "") or ""),
            "display_value": str(first.get("display_value", "") or ""),
        }

    if float(entry.get("mobile_lcp", 0) or 0) >= 6.0:
        return {
            "id": "largest-contentful-paint-element",
            "title": "Largest Contentful Paint element",
            "display_value": "",
        }
    if float(entry.get("mobile_tti", 0) or 0) >= 10.0:
        return {
            "id": "bootup-time",
            "title": "JavaScript execution time",
            "display_value": "",
        }
    return {
        "id": "general-performance",
        "title": "General performance optimization",
        "display_value": "",
    }


def _issue_playbook(issue_id: str) -> Dict[str, Any]:
    playbooks: Dict[str, Dict[str, Any]] = {
        "render-blocking-resources": {
            "task": "Eliminate render-blocking CSS/JS",
            "actions": [
                "Inline critical CSS for above-the-fold content and defer non-critical styles.",
                "Load non-critical JavaScript with defer/async and split vendor bundles used on first paint.",
                "Preload LCP image/font assets and remove non-essential third-party scripts from initial load.",
            ],
        },
        "uses-optimized-images": {
            "task": "Optimize image delivery pipeline",
            "actions": [
                "Convert hero and category images to AVIF/WebP and keep JPEG fallback only where required.",
                "Generate responsive srcset sizes and ensure each template uses the correct size at each breakpoint.",
                "Lazy-load below-the-fold images and preload only the LCP candidate image.",
            ],
        },
        "uses-responsive-images": {
            "task": "Right-size responsive images",
            "actions": [
                "Create responsive image variants for mobile, tablet, and desktop breakpoints.",
                "Apply width/height attributes to prevent layout shifts during image loading.",
                "Preload only the primary hero image and lazy-load all non-critical media.",
            ],
        },
        "unused-javascript": {
            "task": "Reduce unused JavaScript",
            "actions": [
                "Code-split route bundles and load heavy modules only where required.",
                "Remove legacy libraries and dead code paths identified in Lighthouse coverage.",
                "Defer analytics/chat widgets until user interaction or idle callback.",
            ],
        },
        "unused-css-rules": {
            "task": "Trim unused CSS",
            "actions": [
                "Purge unused selectors in production builds and remove legacy stylesheet imports.",
                "Split critical CSS from non-critical component styles.",
                "Consolidate duplicated utility classes and remove render-blocking style bundles.",
            ],
        },
        "server-response-time": {
            "task": "Reduce server response time",
            "actions": [
                "Enable full-page caching for anonymous traffic and tune cache TTL for category/product pages.",
                "Optimize backend query hotspots and remove synchronous dependencies on initial request path.",
                "Add CDN edge caching for HTML where safe and ensure cache headers are consistent.",
            ],
        },
        "document-latency": {
            "task": "Improve HTML document latency",
            "actions": [
                "Enable compression and reduce initial HTML payload by removing non-critical inline scripts.",
                "Cache rendered HTML for common pages and warm cache after deployments.",
                "Profile server middleware order and remove blocking calls on first byte path.",
            ],
        },
        "bootup-time": {
            "task": "Reduce JavaScript main-thread work",
            "actions": [
                "Break long tasks (>50ms) into smaller chunks and defer non-critical hydration.",
                "Replace expensive client-side computations with precomputed server values where possible.",
                "Audit and lazy-load third-party scripts that increase Total Blocking Time.",
            ],
        },
        "mainthread-work-breakdown": {
            "task": "Reduce JavaScript main-thread work",
            "actions": [
                "Break long tasks (>50ms) into smaller chunks and defer non-critical hydration.",
                "Replace expensive client-side computations with precomputed server values where possible.",
                "Audit and lazy-load third-party scripts that increase Total Blocking Time.",
            ],
        },
    }
    return playbooks.get(
        issue_id,
        {
            "task": "Improve core loading performance",
            "actions": [
                "Prioritize LCP resource loading and defer non-critical CSS/JS.",
                "Reduce JavaScript execution on initial render through route-level code splitting.",
                "Re-run Lighthouse after deployment and validate gains against baseline metrics.",
            ],
        },
    )


def _derive_priority_and_hours(entry: Dict[str, Any]) -> Tuple[str, str]:
    mobile_score = int(entry.get("mobile_score", 0) or 0)
    lcp = float(entry.get("mobile_lcp", 0) or 0)
    tti = float(entry.get("mobile_tti", 0) or 0)
    tbt = float(entry.get("mobile_tbt", 0) or 0)

    if mobile_score < 50 or lcp >= 6.0 or tti >= 12.0 or tbt >= 0.8:
        return "High", "8.00"
    if mobile_score < 70 or lcp >= 4.0 or tti >= 8.0 or tbt >= 0.4:
        return "Medium", "4.00"
    return "Low", "2.00"


def _build_task_comment(
    entry: Dict[str, Any], issue: Dict[str, str], actions: List[str]
) -> str:
    baseline = (
        f"Baseline: mobile {entry.get('mobile_score', 0)}, desktop {entry.get('desktop_score', 0)}, "
        f"LCP {entry.get('mobile_lcp', 0)}s, TTI {entry.get('mobile_tti', 0)}s, "
        f"TBT {entry.get('mobile_tbt', 0)}s."
    )

    issue_title = issue.get("title", "").strip()
    issue_display = issue.get("display_value", "").strip()
    issue_clause = ""
    if issue_title and issue_display:
        issue_clause = f" Primary bottleneck: {issue_title} ({issue_display})."
    elif issue_title:
        issue_clause = f" Primary bottleneck: {issue_title}."

    action_clause = " ".join(
        [f"{idx + 1}) {action}" for idx, action in enumerate(actions[:3])]
    )

    done_clause = (
        "Done when: mobile LCP <= 4.0s, TTI <= 10.0s, TBT <= 0.4s, "
        "and mobile performance score improves by at least 15 points for this URL."
    )
    return f"{baseline}{issue_clause} Actions: {action_clause} {done_clause}"


def _default_template_v2_row_hints() -> Dict[str, str]:
    return {
        "category": "Performance",
        "status": "Not Started",
        "approval": "Not Approved",
        "owner": "Web Team",
        "acceptance": (
            "Mobile LCP <= 4.0s, TTI <= 10.0s, TBT <= 0.4s, "
            "mobile performance score improves by at least 15 points."
        ),
    }


def _template_v2_row_hints_from_reference(reference_row: List[Any]) -> Dict[str, str]:
    hints = _default_template_v2_row_hints()
    if not reference_row:
        return hints

    safe = [str(value or "").strip() for value in reference_row]
    if len(safe) >= 22:
        hints["category"] = safe[3] or hints["category"]
        hints["status"] = safe[5] or hints["status"]
        hints["approval"] = safe[6] or hints["approval"]
        hints["acceptance"] = safe[16] or hints["acceptance"]
        hints["owner"] = safe[17] or hints["owner"]
    return hints


def _derive_priority_and_hours_template(entry: Dict[str, Any]) -> Tuple[str, str]:
    priority, est_hours = _derive_priority_and_hours(entry)
    try:
        return priority, str(int(float(est_hours)))
    except Exception:
        return priority, "8"


def _build_template_v2_row(
    entry: Dict[str, Any],
    index: int,
    year: int,
    month: int,
    worst_mobile_index: int,
    hints: Dict[str, str],
) -> List[Any]:
    issue = _choose_primary_issue(entry)
    playbook = _issue_playbook(issue.get("id", ""))
    actions = playbook.get("actions", [])[:3]
    page_label = _page_label_for_template(str(entry.get("url", "") or ""))
    priority, est_hours = _derive_priority_and_hours_template(entry)

    task_id = f"GD-{year}-{month:02d}-{index:03d}"
    date_found = f"{year}-{month:02d}-01"
    developer_actions = "\n".join(
        [f"{idx + 1}) {action}" for idx, action in enumerate(actions)]
    )

    summary = _build_summary_plain_english(
        entry, page_label, index - 1, worst_mobile_index
    )
    business_impact = _build_business_impact(
        entry, page_label, index - 1, worst_mobile_index
    )
    primary_bottleneck = _format_primary_bottleneck(issue)

    return [
        task_id,
        date_found,
        page_label,
        hints.get("category", "Performance"),
        priority,
        hints.get("status", "Not Started"),
        hints.get("approval", "Not Approved"),
        summary,
        business_impact,
        str(int(entry.get("mobile_score", 0) or 0)),
        str(int(entry.get("desktop_score", 0) or 0)),
        f"{float(entry.get('mobile_lcp', 0) or 0):.2f}",
        f"{float(entry.get('mobile_tti', 0) or 0):.2f}",
        f"{float(entry.get('mobile_tbt', 0) or 0):.2f}",
        primary_bottleneck,
        developer_actions,
        hints.get("acceptance", ""),
        hints.get("owner", "Web Team"),
        est_hours,
        "",
        "",
        "",
    ]


def _entry_to_task_row(entry: Dict[str, Any]) -> List[Any]:
    page_ref = _page_reference(str(entry.get("url", "") or ""))
    issue = _choose_primary_issue(entry)
    playbook = _issue_playbook(issue.get("id", ""))
    priority, est_hours = _derive_priority_and_hours(entry)

    task_name = f"{playbook['task']} on {page_ref}"
    comment = _build_task_comment(entry, issue, playbook.get("actions", []))

    return [
        "Not Approved",
        "Not Started",
        priority,
        est_hours,
        task_name,
        "Web Team",
        comment,
    ]


def _normalize_sheet_rows(
    entries: List[Dict[str, Any]],
    template_v2_mode: bool = False,
    sheet_tab: str = "",
    template_reference_row: Optional[List[Any]] = None,
) -> List[List[Any]]:
    rows: List[List[Any]] = []
    if not entries:
        return rows

    if template_v2_mode:
        year, month = _parse_reporting_period_from_tab(sheet_tab)
        hints = _template_v2_row_hints_from_reference(template_reference_row or [])
        worst_mobile_index = min(
            range(len(entries)),
            key=lambda idx: int(entries[idx].get("mobile_score", 0) or 0),
        )
        for idx, entry in enumerate(entries, start=1):
            rows.append(
                _build_template_v2_row(
                    entry=entry,
                    index=idx,
                    year=year,
                    month=month,
                    worst_mobile_index=worst_mobile_index,
                    hints=hints,
                )
            )
        return rows

    for entry in entries:
        rows.append(_entry_to_task_row(entry))
    return rows


def _sheet_range_with_tab(sheet_tab: str, cell_range: str) -> str:
    safe_tab = (sheet_tab or "Sheet1").replace("'", "''")
    return f"'{safe_tab}'!{cell_range}"


def _normalize_tab_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def _resolve_sheet_tab_name(
    requested_tab: str, available_tabs: List[str]
) -> Optional[str]:
    if not available_tabs:
        return None

    requested_clean = (requested_tab or "").strip()
    if not requested_clean:
        return available_tabs[0]

    # Exact (case-insensitive) first.
    for tab in available_tabs:
        if tab.lower() == requested_clean.lower():
            return tab

    # Normalized exact (remove punctuation/spacing) second.
    requested_norm = _normalize_tab_name(requested_clean)
    for tab in available_tabs:
        if _normalize_tab_name(tab) == requested_norm:
            return tab

    return None


def _looks_like_template_v2_headers(headers: List[str]) -> bool:
    if not headers:
        return False
    normalized = [str(h or "").strip().lower() for h in headers]
    expected = [h.lower() for h in TEMPLATE_V2_HEADERS]
    if len(normalized) < len(expected):
        return False
    return normalized[: len(expected)] == expected


def _parse_reporting_period_from_tab(sheet_tab: str) -> Tuple[int, int]:
    match = re.search(r"([A-Za-z]+)\s+(\d{4})", sheet_tab or "")
    if match:
        month_num = MONTH_TO_NUM.get(match.group(1).lower())
        year_num = int(match.group(2))
        if month_num:
            return year_num, month_num
    today = date.today()
    return today.year, today.month


def _page_label_for_template(url: str) -> str:
    try:
        parsed = urlparse(url)
        path = (parsed.path or "").strip()
    except Exception:
        path = ""
    if not path or path == "/":
        return "/ (Homepage)"
    return path


def _build_summary_plain_english(
    entry: Dict[str, Any],
    page_label: str,
    idx: int,
    worst_mobile_index: int,
) -> str:
    lcp = float(entry.get("mobile_lcp", 0) or 0)
    mobile_score = int(entry.get("mobile_score", 0) or 0)

    if page_label == "/ (Homepage)":
        return (
            f"The homepage takes nearly {lcp:.1f} seconds to display its main content on mobile, "
            "which hurts Google rankings and drives away visitors before the page finishes loading."
        )

    page_name = page_label.replace("/", "").replace("-", " ").title()
    if idx == worst_mobile_index:
        return (
            f"The {page_name} page scores only {mobile_score}/100 on mobile and takes over {lcp:.1f} seconds "
            "to display main content, making it the weakest page in this audit."
        )

    return (
        f"The {page_name} page takes nearly {lcp:.1f} seconds to show its main content on mobile. "
        "Users searching for this page are likely to leave before the page fully loads."
    )


def _build_business_impact(
    entry: Dict[str, Any],
    page_label: str,
    idx: int,
    worst_mobile_index: int,
) -> str:
    mobile_score = int(entry.get("mobile_score", 0) or 0)
    desktop_score = int(entry.get("desktop_score", 0) or 0)
    lcp = float(entry.get("mobile_lcp", 0) or 0)

    impact = (
        "Google penalizes pages with poor Core Web Vitals in mobile search. "
        f"With a mobile performance score of {mobile_score}/100 and LCP of {lcp:.2f}s, "
        "this page is likely losing organic traffic and conversions."
    )

    if idx == worst_mobile_index:
        impact = (
            "This is the worst-performing page in the audit and is likely being suppressed in mobile search results. "
            f"At {mobile_score}/100 mobile performance, the page is firmly in Google's poor range for Core Web Vitals."
        )

    if desktop_score < 80:
        impact += f" Desktop score is also weak at {desktop_score}/100, so this page underperforms across both mobile and desktop."

    return impact


def _format_primary_bottleneck(issue: Dict[str, str]) -> str:
    title = (issue.get("title") or "Core Web Vitals issue").strip()
    display = (issue.get("display_value") or "").strip()
    if display:
        return f"{title} ({display})"
    return title


async def _maybe_run_pagespeed_api_writeback(
    task: str,
    user_id: Optional[str],
    connection_id: Optional[str],
) -> Dict[str, Any]:
    is_candidate = _is_pagespeed_sheet_writeback_task(task)
    if not is_candidate:
        return {"applied": False}

    last_successful_step = "none"
    current_step = 1

    if not user_id:
        logger.warning(
            "[BROWSER] Hybrid API writeback skipped: missing user_id for Google tools"
        )
        return {
            "applied": False,
            "fail_step": 1,
            "last_successful_step": last_successful_step,
            "details": ["missing user_id for Google tools"],
        }

    urls = _extract_urls(task)
    if not urls:
        logger.warning("[BROWSER] Hybrid API writeback skipped: no URLs found")
        return {
            "applied": False,
            "fail_step": 1,
            "last_successful_step": last_successful_step,
            "details": ["no URLs found in task prompt"],
        }

    account = _extract_task_field(task, r"choose\s+account") or ""
    sheet_name = _extract_task_field(task, r"open\s+sheet") or "Gate Depot Reports"
    sheet_tab = _extract_task_field(task, r"select\s+tab") or "February 2026"
    cell_range = _extract_write_range(task)
    output_path = (
        _extract_output_json_path(task) or "/tmp/margot_pagespeed_20260207.json"
    )

    try:
        from app.mcp.google_cloud_client import get_google_cloud_client

        gcloud = await get_google_cloud_client()
        tool_args_base: Dict[str, Any] = {"user_id": user_id}
        if connection_id:
            tool_args_base["connection_id"] = connection_id

        # Step 1: Run PageSpeed API for all URLs and normalize payload.
        current_step = 1
        entries: List[Dict[str, Any]] = []
        for url in urls:
            compare_result = await gcloud.call_tool(
                "gcloud_pagespeed_compare_mobile_desktop",
                {**tool_args_base, "url": url, "categories": ["PERFORMANCE"]},
            )
            if not compare_result.get("success"):
                raise _WorkflowStepError(
                    1,
                    f"pagespeed_compare_mobile_desktop failed for {url}: {compare_result.get('error', 'unknown')}",
                    last_successful_step,
                )

            payload = _parse_json_content(compare_result.get("content", ""))
            if not payload:
                raise _WorkflowStepError(
                    1,
                    f"unable to parse PageSpeed result for {url}",
                    last_successful_step,
                )
            entries.append(_normalize_pagespeed_entry(url, payload))

        if len(entries) < 5:
            raise _WorkflowStepError(
                1,
                f"expected at least 5 PageSpeed entries for A2:G6, got {len(entries)}",
                last_successful_step,
            )
        last_successful_step = "Step 1 (PageSpeed API analysis)"

        # Step 2: Save normalized JSON payload.
        current_step = 2
        selected_entries = entries[:5]
        Path(output_path).write_text(json.dumps(selected_entries, indent=2))
        last_successful_step = "Step 2 (normalized JSON payload saved)"

        # Step 3: Resolve target spreadsheet in Drive.
        current_step = 3
        drive_query_name = sheet_name.replace("'", "\\'")
        drive_query = (
            f"name = '{drive_query_name}' and mimeType = "
            "'application/vnd.google-apps.spreadsheet' and trashed = false"
        )
        drive_result = await gcloud.call_tool(
            "gcloud_drive_search_files",
            {**tool_args_base, "query": drive_query, "max_results": 10},
        )
        if not drive_result.get("success"):
            raise _WorkflowStepError(
                3,
                f"drive_search_files failed for '{sheet_name}': {drive_result.get('error', 'unknown')}",
                last_successful_step,
            )

        drive_payload = _parse_json_content(drive_result.get("content", ""))
        files = (
            drive_payload.get("files", []) if isinstance(drive_payload, dict) else []
        )
        if not files:
            raise _WorkflowStepError(
                3,
                f"spreadsheet '{sheet_name}' not found in Drive search",
                last_successful_step,
            )

        spreadsheet = files[0]
        spreadsheet_id = spreadsheet.get("id")
        if not spreadsheet_id:
            raise _WorkflowStepError(
                3,
                f"spreadsheet '{sheet_name}' missing id in Drive result",
                last_successful_step,
            )

        metadata_result = await gcloud.call_tool(
            "gcloud_sheets_get_metadata",
            {
                **tool_args_base,
                "spreadsheet_id": spreadsheet_id,
            },
        )
        if not metadata_result.get("success"):
            raise _WorkflowStepError(
                3,
                f"sheets_get_metadata failed for spreadsheet '{sheet_name}': {metadata_result.get('error', 'unknown')}",
                last_successful_step,
            )

        metadata_payload = _parse_json_content(metadata_result.get("content", ""))
        tabs = [
            (sheet or {}).get("title", "")
            for sheet in (
                metadata_payload.get("sheets", []) if metadata_payload else []
            )
            if (sheet or {}).get("title")
        ]
        resolved_tab = _resolve_sheet_tab_name(sheet_tab, tabs)
        if not resolved_tab:
            raise _WorkflowStepError(
                3,
                (
                    f"sheet tab '{sheet_tab}' not found in spreadsheet '{sheet_name}'. "
                    f"Available tabs: {tabs[:8]}"
                ),
                last_successful_step,
            )

        template_header_result = await gcloud.call_tool(
            "gcloud_sheets_get_values",
            {
                **tool_args_base,
                "spreadsheet_id": spreadsheet_id,
                "range": _sheet_range_with_tab(resolved_tab, "A1:V1"),
                "value_render_option": "FORMATTED_VALUE",
            },
        )
        template_v2_mode = False
        if template_header_result.get("success"):
            header_payload = _parse_json_content(
                template_header_result.get("content", "")
            )
            header_values = header_payload.get("values", []) if header_payload else []
            first_header_row = header_values[0] if header_values else []
            if isinstance(first_header_row, list):
                template_v2_mode = _looks_like_template_v2_headers(
                    [str(value or "") for value in first_header_row]
                )

        template_reference_row: List[Any] = []
        if template_v2_mode:
            reference_result = await gcloud.call_tool(
                "gcloud_sheets_get_values",
                {
                    **tool_args_base,
                    "spreadsheet_id": spreadsheet_id,
                    "range": "'Template v2'!A2:V2",
                    "value_render_option": "FORMATTED_VALUE",
                },
            )
            if reference_result.get("success"):
                reference_payload = _parse_json_content(
                    reference_result.get("content", "")
                )
                reference_values = (
                    reference_payload.get("values", []) if reference_payload else []
                )
                if reference_values and isinstance(reference_values[0], list):
                    template_reference_row = reference_values[0]

        last_successful_step = "Step 3 (spreadsheet resolved in Drive)"

        # Step 4: Write actionable rows to target range.
        current_step = 4
        if template_v2_mode:
            cell_range = _expand_range_to_width(cell_range, len(TEMPLATE_V2_HEADERS))
        sheet_range = _sheet_range_with_tab(resolved_tab, cell_range)
        rows = _normalize_sheet_rows(
            selected_entries,
            template_v2_mode=template_v2_mode,
            sheet_tab=resolved_tab,
            template_reference_row=template_reference_row,
        )

        update_result = await gcloud.call_tool(
            "gcloud_sheets_update_values",
            {
                **tool_args_base,
                "spreadsheet_id": spreadsheet_id,
                "range": sheet_range,
                "values": rows,
                "value_input_option": "RAW",
            },
        )
        if not update_result.get("success"):
            raise _WorkflowStepError(
                4,
                f"sheets_update_values failed for {sheet_range}: {update_result.get('error', 'unknown')}",
                last_successful_step,
            )
        last_successful_step = "Step 4 (Sheets API write to target range)"

        # Step 5: API-level verification of writeback values.
        current_step = 5
        confirm_result = await gcloud.call_tool(
            "gcloud_sheets_get_values",
            {
                **tool_args_base,
                "spreadsheet_id": spreadsheet_id,
                "range": sheet_range,
                "value_render_option": "FORMATTED_VALUE",
            },
        )
        if not confirm_result.get("success"):
            raise _WorkflowStepError(
                5,
                f"sheets_get_values confirmation failed for {sheet_range}: {confirm_result.get('error', 'unknown')}",
                last_successful_step,
            )

        confirm_payload = _parse_json_content(confirm_result.get("content", ""))
        confirm_values = confirm_payload.get("values", []) if confirm_payload else []
        if not _rows_match_expected(rows, confirm_values):
            mismatch_detail = _describe_row_mismatch(rows, confirm_values)
            raise _WorkflowStepError(
                5,
                f"post-write verification mismatch for {sheet_range}: {mismatch_detail}",
                last_successful_step,
            )
        last_successful_step = "Step 5 (Sheets API read-back verification)"

        result_summary = (
            "Backend workflow complete (no browser). "
            f"PageSpeed API analyzed {len(selected_entries)} URLs, payload saved to {output_path}, "
            f"and Google Sheets API wrote and verified {sheet_range} in '{sheet_name}' / '{resolved_tab}'."
        )

        return {
            "applied": True,
            "backend_only_completed": True,
            "result_summary": result_summary,
            "google_account_email": account or "[REDACTED_EMAIL]",
            "sheet_name": sheet_name,
            "sheet_tab": resolved_tab,
            "output_path": output_path,
            "spreadsheet_id": spreadsheet_id,
            "details": [
                f"account={account or '[REDACTED_EMAIL]'}",
                f"sheet={sheet_name}",
                f"tab={resolved_tab}",
                f"range={sheet_range}",
                f"rows={len(selected_entries)}",
                f"template_v2_mode={template_v2_mode}",
            ],
        }
    except _WorkflowStepError as exc:
        logger.warning(
            "[BROWSER] Hybrid API writeback failed at step %s: %s",
            exc.step,
            exc.reason,
        )
        return {
            "applied": False,
            "fail_step": exc.step,
            "last_successful_step": exc.last_successful_step,
            "details": [exc.reason],
        }
    except Exception as exc:
        logger.warning("[BROWSER] Hybrid API writeback failed: %s", exc)
        return {
            "applied": False,
            "fail_step": current_step,
            "last_successful_step": last_successful_step,
            "details": [str(exc)],
        }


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
