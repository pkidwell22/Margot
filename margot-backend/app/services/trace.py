"""
Trace event helpers for the ReAct loop.

Provides:
- emit_trace(): SSE event formatter
- get_tool_category(): Maps tool names to UI categories
- summarize_tool_input(): One-line input summaries for trigger rows
- summarize_tool_output(): One-line output summaries for trigger rows
- detect_output_type(): Determines output rendering mode
- classify_error(): Categorizes errors for UI display
- is_recoverable(): Whether the coordinator should retry

Ticket: MARGOT-TRACE-001
"""

import json
import uuid
import os
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.models.trace import ToolCategory, OutputType


# Feature flag — set EMIT_TRACE_EVENTS=false in .env to disable
TRACE_ENABLED = os.getenv("EMIT_TRACE_EVENTS", "true").lower() != "false"


def generate_trace_id() -> str:
    """Generate a short unique trace ID for grouping events."""
    return uuid.uuid4().hex[:8]


def generate_call_id() -> str:
    """Generate a unique tool call ID."""
    return f"tc_{uuid.uuid4().hex[:8]}"


def create_execution_trace(trace_id: str) -> Dict[str, Any]:
    """Create a persisted trace payload compatible with the frontend UI."""
    return {
        "traceId": trace_id,
        "steps": [],
        "subagents": [],
        "status": "running",
    }


def record_trace_event(
    trace: Optional[Dict[str, Any]],
    event: str,
    data: Dict[str, Any],
    *,
    timestamp: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Apply a trace event to the persisted trace payload."""
    if trace is None:
        return None

    ts = timestamp or datetime.now(timezone.utc).isoformat()

    if event == "step_start":
        step = _find_step(trace, data.get("step"))
        if step is None:
            trace["steps"].append(
                {
                    "step": data.get("step"),
                    "toolCalls": [],
                    "status": "running",
                    "startedAt": ts,
                }
            )
        return trace

    if event == "reasoning":
        step = _find_step(trace, data.get("step")) or _last_step(trace)
        if step is not None:
            step["reasoning"] = _append_reasoning(
                step.get("reasoning"), data.get("text", "")
            )
            step["reasoningPartial"] = bool(data.get("is_partial", False))
        return trace

    if event == "provider_reasoning":
        step = _find_step(trace, data.get("step")) or _last_step(trace)
        if step is not None:
            pr = step.get("providerReasoning") or {
                "text": "",
                "details": [],
                "isPartial": True,
                "hasOpaque": False,
            }
            if data.get("text"):
                pr["text"] = _append_inline_reasoning(pr.get("text"), data["text"])
            if data.get("details"):
                pr["details"].extend(data["details"])
                # Extract readable text from detail objects so the persisted
                # trace matches what the frontend builds during live streaming
                # (useTrace.ts provider_reasoning handler).
                for d in data["details"]:
                    if isinstance(d, dict):
                        dtype = d.get("type", "")
                        if dtype == "reasoning.text" and d.get("text"):
                            pr["text"] = _append_inline_reasoning(
                                pr.get("text"), d["text"]
                            )
                        elif dtype == "reasoning.summary" and d.get("summary"):
                            pr["text"] = _append_reasoning(pr.get("text"), d["summary"])
            if data.get("has_opaque"):
                pr["hasOpaque"] = True
            pr["isPartial"] = bool(data.get("is_partial", True))
            step["providerReasoning"] = pr
        return trace

    if event == "tool_start":
        step = _find_step(trace, data.get("step")) or _last_step(trace)
        if step is not None:
            step["toolCalls"].append(
                {
                    "callId": data.get("call_id"),
                    "toolName": data.get("tool_name"),
                    "displayName": data.get("display_name"),
                    "category": data.get("category", "tool"),
                    "status": "running",
                    "inputSummary": data.get("input_summary", ""),
                    "inputFull": data.get("input_full") or {},
                    "startedAt": ts,
                    "parallelGroup": data.get("parallel_group"),
                }
            )
        return trace

    if event == "tool_progress":
        tool = _find_tool(trace, data.get("call_id"))
        if tool is not None:
            tool["outputSummary"] = data.get("progress_text")
        return trace

    if event == "tool_complete":
        tool = _find_tool(trace, data.get("call_id"))
        if tool is not None:
            tool["status"] = "success"
            tool["outputSummary"] = data.get("output_summary")
            tool["outputFull"] = data.get("output_full")
            tool["outputType"] = data.get("output_type", "text")
            tool["durationMs"] = data.get("duration_ms")
            tool["tokenUsage"] = data.get("token_usage")
            tool["completedAt"] = ts
        return trace

    if event == "tool_error":
        tool = _find_tool(trace, data.get("call_id"))
        if tool is not None:
            tool["status"] = "error"
            tool["error"] = data.get("error")
            tool["errorType"] = data.get("error_type")
            tool["durationMs"] = data.get("duration_ms")
            tool["completedAt"] = ts
        return trace

    if event == "step_complete":
        step = _find_step(trace, data.get("step"))
        if step is not None:
            step["status"] = "complete"
            step["completedAt"] = ts
        if not data.get("has_more", False):
            trace["status"] = "complete"
        return trace

    if event == "fallback":
        trace["fallbackInfo"] = {
            "originalModel": data.get("original_model"),
            "fallbackModel": data.get("fallback_model"),
            "reason": data.get("reason"),
            "failures": data.get("failures", []),
            "step": data.get("step"),
            "timestamp": ts,
        }
        return trace

    return trace


def _find_step(trace: Dict[str, Any], step_number: Any) -> Optional[Dict[str, Any]]:
    for step in trace.get("steps", []):
        if step.get("step") == step_number:
            return step
    return None


def _last_step(trace: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    steps = trace.get("steps", [])
    return steps[-1] if steps else None


def _find_tool(trace: Dict[str, Any], call_id: Any) -> Optional[Dict[str, Any]]:
    for step in trace.get("steps", []):
        for tool in step.get("toolCalls", []):
            if tool.get("callId") == call_id:
                return tool
    return None


def _append_reasoning(existing: Optional[str], next_text: str) -> str:
    current = (existing or "").strip()
    incoming = _repair_reasoning_formatting((next_text or "").strip())

    if not current:
        return incoming
    if not incoming or incoming in current:
        return current
    return f"{current}\n{incoming}"


def _append_inline_reasoning(existing: Optional[str], next_text: str) -> str:
    current = existing or ""
    incoming = _repair_reasoning_formatting(next_text or "")

    if not current:
        return incoming.strip()
    if not incoming.strip() or incoming in current:
        return current

    needs_space = not current[-1].isspace() and not incoming[0].isspace()
    return f"{current}{' ' if needs_space else ''}{incoming}"


def _repair_reasoning_formatting(text: str) -> str:
    """Collapse pathological token-per-line reasoning into readable prose."""
    raw = text or ""
    if "\n" not in raw:
        return raw

    lines = raw.split("\n")
    non_empty_lines = [line for line in lines if line.strip()]
    if len(non_empty_lines) < 8:
        return raw

    short_line_count = 0
    for line in non_empty_lines:
        trimmed = line.strip()
        word_count = len([word for word in trimmed.split() if word])
        if word_count <= 3 and len(trimmed) <= 24:
            short_line_count += 1

    short_line_ratio = short_line_count / len(non_empty_lines)
    if short_line_ratio < 0.7:
        return raw

    return (
        " ".join(line.strip() for line in non_empty_lines)
        .replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2212", "-")
        .replace("\u2011", "-")
        .replace("\u00a0", " ")
        .replace("\xad", "")
        .replace("\ufeff", "")
        .replace("\u200b", "")
        .replace("\u2060", "")
        .replace("\u2009", " ")
        .replace("\u200a", " ")
        .replace("\u202f", " ")
        .replace("\u2002", " ")
        .replace("\u2003", " ")
        .replace("\u2004", " ")
        .replace("\u2005", " ")
        .replace("\u2006", " ")
        .replace("\u2007", " ")
        .replace("\u2008", " ")
        .replace("\u2000", " ")
        .replace("\u2001", " ")
    ).strip()


def summarize_user_intent(query: str, max_len: int = 160) -> str:
    """Convert the user request into a short trace-friendly summary."""
    cleaned = re.sub(r"\[[^\]]+\]", "", (query or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return "Understand the request and determine the next useful action."
    return cleaned[: max_len - 3] + "..." if len(cleaned) > max_len else cleaned


def build_reasoning_intro(query: str, step: int) -> str:
    """Initial step reasoning summary shown before tool execution."""
    intent = summarize_user_intent(query)
    if step <= 1:
        return f"Checking current evidence for: {intent}"
    return f"Using the latest findings to keep narrowing in on: {intent}"


def build_tool_rationale(display_names: list[str], input_summaries: list[str]) -> str:
    """Reasoning summary emitted when the model selects tools."""
    if not display_names:
        return "No additional tools were needed for this step."

    counts = Counter(display_names)
    tool_parts = [
        f"{count} {name}" if count > 1 else name for name, count in counts.items()
    ]
    tools = ", ".join(tool_parts[:3])
    if len(tool_parts) > 3:
        tools += f", +{len(tool_parts) - 3} more"

    examples = [
        clean_trace_text(summary, max_len=72) for summary in input_summaries if summary
    ][:2]
    detail = " | ".join(examples)
    rationale = f"Using {tools} to gather the missing evidence for this step."
    if detail:
        rationale += f" Focused on: {detail}."

    return rationale


def build_result_update(output_summaries: list[str], has_more: bool) -> str:
    """Reasoning summary emitted after tool execution completes."""
    findings = [
        clean_trace_text(summary, max_len=88) for summary in output_summaries if summary
    ][:3]
    if findings:
        summary = "; ".join(findings)
        if has_more:
            return f"Found: {summary}. Continuing to cross-check before answering."
        return f"Found: {summary}. Ready to write the response."

    if has_more:
        return "Tool results came back, and another pass is needed before answering."
    return "Tool results came back, and there is enough context to write the response."


def summarize_reasoning_result(tool_name: str, result: Any) -> str:
    """Concise result summary specifically for reasoning traces."""
    try:
        if tool_name in ("search_web", "firecrawl_search") and isinstance(result, str):
            query_match = re.search(
                r"SEARCH COMPLETED SUCCESSFULLY for '([^']+)'", result
            )
            count_match = re.search(
                r"YOU NOW HAVE (\d+) COMPREHENSIVE SEARCH RESULTS", result
            )
            query = query_match.group(1) if query_match else None
            count = count_match.group(1) if count_match else None
            if query and count:
                return f'Collected {count} search results for "{query}".'
            if query:
                return f'Search results ready for "{query}".'

        if tool_name == "firecrawl_scrape" and isinstance(result, dict):
            url = result.get("url")
            if url:
                return f"Scraped {url}."

        if isinstance(result, dict):
            if "results" in result and isinstance(result["results"], list):
                return f"Found {len(result['results'])} results."
            if "rows" in result and isinstance(result["rows"], list):
                return f"Returned {len(result['rows'])} rows."

        return clean_trace_text(summarize_tool_output(result), max_len=88)
    except Exception:
        return "Completed successfully."


def clean_trace_text(text: str, max_len: int = 120) -> str:
    """Remove prompt-like instructions and noisy formatting from trace text."""
    if not text:
        return ""

    cleaned = re.sub(r"\s+", " ", str(text)).strip()
    cleaned = re.sub(
        r"^SEARCH COMPLETED SUCCESSFULLY for '[^']+'\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"^(Searching|Writing|Editing|Typing):\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"YOU NOW HAVE \d+ COMPREHENSIVE SEARCH RESULTS BELOW\.?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"READ THEM ALL CAREFULLY.*?(?=RESULTS:|$)", "", cleaned, flags=re.IGNORECASE
    )
    cleaned = re.sub(r"DO NOT say .*?(?=RESULTS:|$)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"RESULTS:\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"Each result includes metadata.*?(?=With \d+ results|$)",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"With \d+ results, you have multiple sources to cross-reference for accuracy\.?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = cleaned.strip(" .:-")

    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 3].rstrip() + "..."

    return cleaned


def emit_trace(
    event: str,
    trace_id: str,
    data: dict,
    *,
    timestamp: Optional[str] = None,
) -> Optional[str]:
    """
    Format a trace event as an SSE data line.

    Returns None if trace events are disabled, allowing callers to
    simply yield the result without conditional checks.

    Usage in ReAct loop:
        if sse_line := emit_trace("tool_start", trace_id, {...}):
            yield sse_line
    """
    if not TRACE_ENABLED:
        return None

    event_data = {
        "type": "trace",
        "trace_id": trace_id,
        "event": event,
        "data": data,
        "timestamp": timestamp or datetime.now(timezone.utc).isoformat(),
    }
    return f"data: {json.dumps(event_data)}\n\n"


# ---------------------------------------------------------------------------
# Tool Category Mapping
# ---------------------------------------------------------------------------

# Maps internal tool names to UI categories for icon selection.
# Tools not listed here default to ToolCategory.TOOL ("wrench" icon).
TOOL_CATEGORIES: Dict[str, str] = {
    # Search
    "search_web": "search",
    "firecrawl_search": "search",
    "firecrawl_scrape": "search",
    "search_knowledge_base": "search",
    "lookup_wikipedia": "search",
    "search_arxiv": "search",
    "search_pubmed": "search",
    "search_stackexchange": "search",
    # File operations (Desktop Commander)
    "read_file": "file",
    "write_file": "file",
    "edit_file": "file",
    "list_directory": "file",
    "search_files": "file",
    "execute_command": "file",
    "create_directory": "file",
    "move_file": "file",
    "get_file_info": "file",
    "read_multiple_files": "file",
    "list_directory_tree": "file",
    "read_output": "file",
    "force_terminate": "file",
    "list_sessions": "file",
    "list_processes": "file",
    "kill_process": "file",
    # GitHub
    "github_search_repositories": "github",
    "github_search_code": "github",
    "github_get_file_contents": "github",
    "github_create_issue": "github",
    "github_create_pull_request": "github",
    "github_list_issues": "github",
    "github_get_issue": "github",
    "github_push_files": "github",
    "github_create_or_update_file": "github",
    "github_create_branch": "github",
    "github_list_branches": "github",
    "github_list_commits": "github",
    "github_search_issues": "github",
    "github_update_issue": "github",
    "github_add_issue_comment": "github",
    "github_fork_repository": "github",
    "github_create_repository": "github",
    # Google Analytics / Search Console / Merchant Center
    "gcloud_run_ga4_report": "analytics",
    "gcloud_run_realtime_report": "analytics",
    "gcloud_list_ga4_properties": "analytics",
    "gcloud_search_console_query": "analytics",
    "gcloud_gsc_query": "analytics",
    "gcloud_gsc_list_sitemaps": "analytics",
    "gcloud_gsc_inspect_url": "analytics",
    "gcloud_merchant_list_products": "analytics",
    "gcloud_merchant_get_product": "analytics",
    "gcloud_pagespeed_analyze": "analytics",
    # Gmail
    "gcloud_gmail_send_message": "email",
    "gcloud_gmail_search_messages": "email",
    "gcloud_gmail_get_message": "email",
    "gcloud_gmail_reply_to_message": "email",
    "gcloud_gmail_trash_message": "email",
    "gcloud_gmail_list_labels": "email",
    # Google Drive
    "gcloud_drive_search_files": "drive",
    "gcloud_drive_get_file": "drive",
    "gcloud_drive_list_files": "drive",
    "gcloud_drive_read_file": "drive",
    "gcloud_drive_upload_file": "drive",
    "gcloud_drive_create_folder": "drive",
    # Google Sheets
    "gcloud_sheets_get_values": "sheets",
    "gcloud_sheets_update_values": "sheets",
    "gcloud_sheets_append_values": "sheets",
    "gcloud_sheets_get_spreadsheet": "sheets",
    # Google Calendar
    "gcloud_calendar_list_events": "calendar",
    "gcloud_calendar_get_event": "calendar",
    "gcloud_calendar_create_event": "calendar",
    "gcloud_calendar_update_event": "calendar",
    "gcloud_calendar_delete_event": "calendar",
    # Browser automation
    "browser_navigate": "browser",
    "browser_click": "browser",
    "browser_type": "browser",
    "browser_screenshot": "browser",
    "browser_snapshot": "browser",
    "browser_scroll": "browser",
    "browser_extract": "browser",
    "browser_wait": "browser",
    "browser_press_key": "browser",
    "browser_wait_for": "browser",
    "browser_control": "browser",
    # Voice
    "text_to_speech": "voice",
    # Image generation
    "generate_image": "image",
    "edit_image": "image",
    "blend_images": "image",
    # Video generation
    "generate_video": "video",
    # Research
    "light_research": "research",
    "deep_research": "research",
}


def get_tool_category(tool_name: str) -> str:
    """Map a tool name to its UI category for icon selection."""
    return TOOL_CATEGORIES.get(tool_name, "tool")


# ---------------------------------------------------------------------------
# Input/Output Summarizers
# ---------------------------------------------------------------------------


def summarize_tool_input(tool_name: str, arguments: Dict[str, Any]) -> str:
    """
    Generate a one-line summary of tool input for the trigger row.

    Each tool category gets a custom summarizer that extracts the most
    relevant field(s) into a human-readable string.
    """
    try:
        # Search tools
        if tool_name in (
            "search_web",
            "firecrawl_search",
            "lookup_wikipedia",
            "search_arxiv",
            "search_pubmed",
            "search_stackexchange",
        ):
            query = arguments.get("query", "")
            return f'Searching: "{query}"'

        if tool_name == "firecrawl_scrape":
            return arguments.get("url", "unknown URL")

        # File tools
        if tool_name == "read_file":
            return arguments.get("path", "unknown file")

        if tool_name == "write_file":
            path = arguments.get("path", "unknown file")
            return f"Writing: {path}"

        if tool_name == "edit_file":
            path = arguments.get("path", "unknown file")
            return f"Editing: {path}"

        if tool_name == "list_directory":
            return arguments.get("path", ".")

        if tool_name == "search_files":
            pattern = arguments.get("pattern", arguments.get("query", ""))
            return f'Pattern: "{pattern}"'

        if tool_name == "execute_command":
            cmd = arguments.get("command", "")
            return cmd[:80] + ("..." if len(cmd) > 80 else "")

        # GitHub tools
        if tool_name == "github_search_repositories":
            return f'Repos: "{arguments.get("query", "")}"'

        if tool_name == "github_search_code":
            return f'Code: "{arguments.get("query", "")}"'

        if tool_name == "github_get_file_contents":
            repo = arguments.get("repo", "")
            path = arguments.get("path", "")
            return f"{repo}/{path}"

        if tool_name in ("github_create_issue", "github_create_pull_request"):
            return arguments.get("title", "")[:80]

        # Gmail tools
        if tool_name == "gcloud_gmail_send_message":
            to = arguments.get("to", "")
            subject = arguments.get("subject", "")
            return f"To: {to} - {subject}"[:80]

        if tool_name == "gcloud_gmail_search_messages":
            return f'Gmail: "{arguments.get("query", "")}"'

        if tool_name == "gcloud_gmail_get_message":
            return f"Email ID: {arguments.get('message_id', '')}"

        # Calendar tools
        if tool_name == "gcloud_calendar_create_event":
            return arguments.get("summary", "New event")

        if tool_name == "gcloud_calendar_list_events":
            return f"Next {arguments.get('max_results', 10)} events"

        # Google Cloud tools (generic gcloud_* prefix)
        if tool_name.startswith("gcloud_"):
            from app.routers.chat_tools import TOOL_DISPLAY_NAMES

            display = TOOL_DISPLAY_NAMES.get(tool_name, tool_name)
            prop_id = arguments.get("property_id", arguments.get("site_url", ""))
            return f"{display}: {prop_id}" if prop_id else display

        # Browser tools
        if tool_name == "browser_navigate":
            return arguments.get("url", "")[:80]

        if tool_name == "browser_click":
            return arguments.get("selector", arguments.get("text", ""))[:60]

        if tool_name == "browser_type":
            return f'Typing: "{arguments.get("text", "")[:40]}"'

        # Image/Video
        if tool_name == "generate_image":
            return arguments.get("prompt", "")[:80]

        if tool_name == "generate_video":
            return arguments.get("prompt", "")[:80]

        # Voice
        if tool_name == "text_to_speech":
            text = arguments.get("text", "")
            return text[:60] + ("..." if len(text) > 60 else "")

        # Default: show truncated JSON
        raw = json.dumps(arguments, default=str)
        return raw[:100] + ("..." if len(raw) > 100 else "")

    except Exception:
        return json.dumps(arguments, default=str)[:100]


def summarize_tool_output(result: Any) -> str:
    """
    Generate a one-line summary of tool output for the trigger row.
    """
    try:
        if result is None:
            return "No output"

        if isinstance(result, dict):
            # Common patterns in tool results
            if "rows" in result:
                count = len(result["rows"])
                return f"Retrieved {count} row{'s' if count != 1 else ''}"

            if "results" in result:
                count = len(result["results"])
                return f"Found {count} result{'s' if count != 1 else ''}"

            if "items" in result:
                count = len(result["items"])
                return f"{count} item{'s' if count != 1 else ''}"

            if "content" in result:
                content = str(result["content"])
                return content[:120] + ("..." if len(content) > 120 else "")

            if "message" in result:
                return str(result["message"])[:120]

            if "url" in result:
                return str(result["url"])[:120]

            if "error" in result:
                return f"Error: {result['error']}"[:120]

        if isinstance(result, list):
            return f"{len(result)} items"

        if isinstance(result, str):
            return result[:120] + ("..." if len(result) > 120 else "")

        text = str(result)
        return text[:120] + ("..." if len(text) > 120 else "")

    except Exception:
        return "Output available"


def detect_output_type(result: Any) -> str:
    """Determine the output rendering mode for the trace UI."""
    if result is None:
        return "text"

    if isinstance(result, dict):
        # Check for image URLs
        if any(k in result for k in ("image_url", "image_path", "thumbnail_url")):
            return "image"

        # Check for diff content
        if any(k in result for k in ("diff", "changes", "patch")):
            return "diff"

        # Check for markdown content
        if "markdown" in result or "report" in result:
            return "markdown"

        # Check for error
        if "error" in result and isinstance(result.get("error"), str):
            return "error"

        return "json"

    if isinstance(result, str):
        # Heuristic: if it looks like markdown, render as markdown
        if result.startswith("#") or "\n## " in result or "```" in result:
            return "markdown"
        return "text"

    if isinstance(result, list):
        return "json"

    return "text"


# ---------------------------------------------------------------------------
# Error Classification
# ---------------------------------------------------------------------------

ERROR_PATTERNS = {
    "auth_error": [
        "oauth",
        "token expired",
        "unauthorized",
        "403",
        "401",
        "credentials",
    ],
    "rate_limit": ["rate limit", "429", "too many requests", "quota"],
    "not_found": ["not found", "404", "does not exist", "no such"],
    "timeout": ["timeout", "timed out", "deadline exceeded"],
    "permission": ["permission denied", "access denied", "forbidden"],
    "validation": ["invalid", "validation", "schema", "required field"],
    "network": ["connection", "dns", "unreachable", "network"],
    "server_error": [
        "500",
        "502",
        "503",
        "internal server error",
        "bad gateway",
        "service unavailable",
    ],
    "billing_error": ["insufficient credits", "402", "billing"],
}


def classify_error(error: Exception) -> str:
    """Categorize an error for UI display."""
    error_str = str(error).lower()
    for error_type, patterns in ERROR_PATTERNS.items():
        if any(p in error_str for p in patterns):
            return error_type
    return "unknown"


def is_recoverable(error: Exception) -> bool:
    """Whether the coordinator might retry after this error."""
    error_type = classify_error(error)
    return error_type in ("rate_limit", "timeout", "network")
