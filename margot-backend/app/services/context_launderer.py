"""Context Launderer — canonical service for processing tool results before LLM context injection.

Replaces ad-hoc summarization, truncation, and raw-pass patterns across:
  - Streaming chat (coordinator)
  - Non-streaming chat (coordinator)
  - Task executor
  - Legacy deep research
  - Deep Research V2

Single entry point: process_for_llm()
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from app.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ALREADY_LAUNDERED_KEY = "__cl_processed__"
"""Marker key set on dicts that have already been processed (e.g. by V2 workers).
Detection: isinstance(raw_result, dict) and raw_result.get(ALREADY_LAUNDERED_KEY) is True
"""

_WORKSPACE_EXACT_PREFIXES = (
    "gcloud_docs_",
    "gcloud_slides_",
    "gcloud_sheets_",
    "docs_",
    "slides_",
    "sheets_",
)


# ---------------------------------------------------------------------------
# Data contracts
# ---------------------------------------------------------------------------


class ProcessingMode(str, Enum):
    RAW = "raw"
    SUMMARY = "summary"
    TRUNCATED = "truncated"
    ALREADY_PROCESSED = "already_processed"


@dataclass(frozen=True)
class LaunderedResult:
    content: str
    mode: ProcessingMode
    original_size_chars: int
    laundered_size_chars: int
    tool_name: str
    source_context: Optional[str] = None
    strategy: Optional[str] = None
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def mark_as_processed(result_dict: dict) -> dict:
    """Set the already-processed marker on a dict. Mutates in-place and returns it."""
    result_dict[ALREADY_LAUNDERED_KEY] = True
    return result_dict


def _is_already_processed(raw_result: Any) -> bool:
    return (
        isinstance(raw_result, dict) and raw_result.get(ALREADY_LAUNDERED_KEY) is True
    )


def should_preserve_exact_for_tool(tool_name: str) -> bool:
    """Return True when a tool result should bypass laundering.

    Google Docs, Slides, and Sheets results should stay exact because the
    coordinator often needs precise structure, block boundaries, table/cell
    data, and other edit-critical context that summary laundering can destroy.
    """
    return isinstance(tool_name, str) and tool_name.startswith(
        _WORKSPACE_EXACT_PREFIXES
    )


def _serialize(raw_result: Any, *, strip_marker: bool = False) -> str:
    """Best-effort serialization of a tool result to string.

    Args:
        strip_marker: If True and raw_result is a dict, remove the
            ALREADY_LAUNDERED_KEY before serializing so internal
            bookkeeping doesn't leak into LLM context.
    """
    if isinstance(raw_result, str):
        return raw_result
    if (
        strip_marker
        and isinstance(raw_result, dict)
        and ALREADY_LAUNDERED_KEY in raw_result
    ):
        # Shallow copy to avoid mutating the caller's dict
        raw_result = {k: v for k, v in raw_result.items() if k != ALREADY_LAUNDERED_KEY}
    try:
        return json.dumps(raw_result, default=str)
    except (TypeError, ValueError):
        return str(raw_result)


def _extract_search_result_items(raw_result: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_result, dict):
        return []
    results = raw_result.get("results")
    if not isinstance(results, list):
        return []
    return [item for item in results if isinstance(item, dict)]


def _host_from_url(url: str) -> str:
    match = re.match(r"https?://([^/]+)", url or "")
    if not match:
        return ""
    return match.group(1).removeprefix("www.")


def _summarize_search_results_structured(raw_result: Any) -> Optional[str]:
    items = _extract_search_result_items(raw_result)
    if not items:
        return None

    domains: list[str] = []
    bullets: list[str] = []
    for item in items[:5]:
        title = str(item.get("title") or "Untitled").strip()
        snippet = str(item.get("snippet") or item.get("description") or "").strip()
        url = str(item.get("url") or "").strip()
        domain = _host_from_url(url)
        if domain and domain not in domains:
            domains.append(domain)

        if snippet:
            snippet = re.sub(r"\s+", " ", snippet)
            snippet = snippet[:180].rstrip()
        line = f"- {title}"
        if domain:
            line += f" ({domain})"
        if snippet:
            line += f": {snippet}"
        bullets.append(line)

    summary_lines = [f"Found {len(items)} search results."]
    if domains:
        summary_lines.append(f"Top sources: {', '.join(domains[:5])}.")
    summary_lines.extend(bullets)
    return "\n".join(summary_lines)


def _source_enabled(source_context: Optional[str]) -> bool:
    """Check per-source-context flag. Unknown sources default to enabled."""
    if source_context in ("coordinator",):
        return settings.context_launderer_coordinator_enabled
    if source_context in ("task_executor",):
        return settings.context_launderer_task_executor_enabled
    if source_context in ("deep_research", "deep_research_v2"):
        return settings.context_launderer_research_enabled
    return True


# ---------------------------------------------------------------------------
# Context Launderer
# ---------------------------------------------------------------------------


class ContextLaunderer:
    """Policy-driven tool result processing for LLM context injection."""

    def __init__(self, llm_service=None):
        self._llm_service = llm_service

        fast_model = settings.fast_model
        if "/" not in fast_model:
            fast_model = f"openai/{fast_model}"
        self._summarization_model = fast_model

        # Per-tool thresholds (chars) — migrated from ToolResultSummarizer
        self._thresholds: dict[str, int] = {
            "search_web": 5000,
            "gcloud_run_ga4_report": 10000,
            "run_ga4_report": 10000,
            "read_file": 5000,
            "file_read": 5000,
            "github_search_repos": 5000,
            "gcloud_gmail_search_messages": 10000,
            "gmail_search_messages": 10000,
            "gcloud_gmail_list_messages": 10000,
            "gmail_list_messages": 10000,
            "gcloud_gmail_get_message": 12000,
            "gmail_get_message": 12000,
            "gcloud_gmail_get_thread": 15000,
            "gmail_get_thread": 15000,
            "gcloud_drive_search_files": 3000,
            "drive_search_files": 3000,
            "default": 5000,
        }

        # Global process-lifetime metrics
        self._metrics_lock = asyncio.Lock()
        self._global_metrics: dict[str, Any] = {
            "total_processed": 0,
            "mode_distribution": {m.value: 0 for m in ProcessingMode},
            "total_original_chars": 0,
            "total_laundered_chars": 0,
            "helper_model_failures": 0,
            "total_laundering_ms": 0.0,
            "avg_laundering_ms": 0.0,
            "process_start_time": datetime.utcnow().isoformat(),
        }

    @property
    def llm_service(self):
        if self._llm_service is None:
            from app.services.llm_service import get_llm_service

            self._llm_service = get_llm_service()
        return self._llm_service

    def get_metrics(self) -> dict:
        """Return a copy of global process-lifetime metrics."""
        return dict(self._global_metrics)

    async def _record_metrics(self, result: LaunderedResult, elapsed_ms: float) -> None:
        async with self._metrics_lock:
            m = self._global_metrics
            m["total_processed"] += 1
            m["mode_distribution"][result.mode.value] += 1
            m["total_original_chars"] += result.original_size_chars
            m["total_laundered_chars"] += result.laundered_size_chars
            m["total_laundering_ms"] += elapsed_ms
            m["avg_laundering_ms"] = (
                m["total_laundering_ms"] / m["total_processed"]
                if m["total_processed"]
                else 0.0
            )

    async def _record_failure(self) -> None:
        async with self._metrics_lock:
            self._global_metrics["helper_model_failures"] += 1

    async def _finalize_result(
        self,
        result: LaunderedResult,
        start_time: float,
        note: Optional[str] = None,
    ) -> LaunderedResult:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        await self._record_metrics(result, elapsed_ms)

        chars_saved = result.original_size_chars - result.laundered_size_chars
        saved_pct = (
            (chars_saved / result.original_size_chars) * 100
            if result.original_size_chars > 0
            else 0.0
        )
        logger.info(
            "[CL][PERF] tool=%s source=%s mode=%s strategy=%s elapsed_ms=%.1f original_chars=%d final_chars=%d chars_saved=%d saved_pct=%.1f%s",
            result.tool_name,
            result.source_context or "unknown",
            result.mode.value,
            result.strategy or "unknown",
            elapsed_ms,
            result.original_size_chars,
            result.laundered_size_chars,
            chars_saved,
            saved_pct,
            f" note={note}" if note else "",
        )
        return result

    # -------------------------------------------------------------------
    # Entry point
    # -------------------------------------------------------------------

    async def process_for_llm(
        self,
        tool_name: str,
        raw_result: Any,
        source_context: Optional[str] = None,
        preserve_exact: bool = False,
        max_output_chars: Optional[int] = None,
    ) -> LaunderedResult:
        """Process a single tool result for LLM context injection.

        Args:
            tool_name: Name of the tool that produced the result.
            raw_result: Dict, str, or list from tool execution.
            source_context: "coordinator", "task_executor", "deep_research", "deep_research_v2".
            preserve_exact: Skip all processing, return as-is.
            max_output_chars: Override default truncation ceiling. None = per-tool default.
        """
        start_time = time.perf_counter()

        # --- preserve_exact bypass ---
        preserve_exact = preserve_exact or should_preserve_exact_for_tool(tool_name)
        if preserve_exact:
            content = _serialize(raw_result)
            result = LaunderedResult(
                content=content,
                mode=ProcessingMode.RAW,
                original_size_chars=len(content),
                laundered_size_chars=len(content),
                tool_name=tool_name,
                source_context=source_context,
                strategy="preserve_exact",
            )
            return await self._finalize_result(
                result, start_time, note="preserve_exact"
            )

        # --- already-processed detection ---
        if _is_already_processed(raw_result):
            content = _serialize(raw_result, strip_marker=True)
            original_size = len(content)
            if max_output_chars and len(content) > max_output_chars:
                content = content[:max_output_chars] + "... [truncated]"
            result = LaunderedResult(
                content=content,
                mode=ProcessingMode.ALREADY_PROCESSED,
                original_size_chars=original_size,
                laundered_size_chars=len(content),
                tool_name=tool_name,
                source_context=source_context,
                strategy="already_processed",
            )
            return await self._finalize_result(
                result, start_time, note="already_processed"
            )

        # --- global / per-source kill switch ---
        if not settings.context_launderer_enabled or not _source_enabled(
            source_context
        ):
            content = _serialize(raw_result)
            original_size = len(content)
            if max_output_chars and len(content) > max_output_chars:
                content = content[:max_output_chars] + "... [truncated]"
                mode = ProcessingMode.TRUNCATED
            else:
                mode = ProcessingMode.RAW
            logger.debug(
                "[CL] Laundering disabled (global=%s, source=%s) — %s mode for %s",
                settings.context_launderer_enabled,
                source_context,
                mode.value,
                tool_name,
            )
            result = LaunderedResult(
                content=content,
                mode=mode,
                original_size_chars=original_size,
                laundered_size_chars=len(content),
                tool_name=tool_name,
                source_context=source_context,
                strategy="disabled",
            )
            return await self._finalize_result(result, start_time, note="disabled")

        # --- serialize and measure ---
        serialized = _serialize(raw_result)
        original_size = len(serialized)

        threshold = self._thresholds.get(tool_name, self._thresholds["default"])

        if original_size <= threshold:
            # Small result — pass through, but cap if max_output_chars set
            content = serialized
            if max_output_chars and len(content) > max_output_chars:
                content = content[:max_output_chars] + "... [truncated]"
                mode = ProcessingMode.TRUNCATED
            else:
                mode = ProcessingMode.RAW
            result = LaunderedResult(
                content=content,
                mode=mode,
                original_size_chars=original_size,
                laundered_size_chars=len(content),
                tool_name=tool_name,
                source_context=source_context,
                strategy="pass_through",
            )
            return await self._finalize_result(
                result,
                start_time,
                note=f"below_threshold={threshold}",
            )

        # --- Large result: summarize via LLM ---
        try:
            if tool_name == "search_web":
                structured_summary = _summarize_search_results_structured(raw_result)
                if structured_summary:
                    content = f"[SUMMARIZED] {structured_summary}"
                    if max_output_chars and len(content) > max_output_chars:
                        content = content[:max_output_chars] + "... [truncated]"
                    result = LaunderedResult(
                        content=content,
                        mode=ProcessingMode.SUMMARY,
                        original_size_chars=original_size,
                        laundered_size_chars=len(content),
                        tool_name=tool_name,
                        source_context=source_context,
                        strategy="structured_search_extract",
                    )
                    return await self._finalize_result(
                        result,
                        start_time,
                        note=f"threshold={threshold} strategy=structured_search_extract",
                    )

            summary = await self._summarize(tool_name, serialized)
            content = f"[SUMMARIZED] {summary}"

            # Apply ceiling
            if max_output_chars and len(content) > max_output_chars:
                content = content[:max_output_chars] + "... [truncated]"

            result = LaunderedResult(
                content=content,
                mode=ProcessingMode.SUMMARY,
                original_size_chars=original_size,
                laundered_size_chars=len(content),
                tool_name=tool_name,
                source_context=source_context,
                strategy="llm_summary",
            )
            return await self._finalize_result(
                result,
                start_time,
                note=f"threshold={threshold} summarizer_model={self._summarization_model}",
            )

        except Exception as e:
            await self._record_failure()
            logger.error("[CL] Summarization failed for %s: %s", tool_name, e)

            # Fallback: truncated
            fallback_limit = max_output_chars or 5000
            content = (
                serialized[:fallback_limit]
                + "\n\n... (truncated due to size, summarization failed)"
            )

            result = LaunderedResult(
                content=content,
                mode=ProcessingMode.TRUNCATED,
                original_size_chars=original_size,
                laundered_size_chars=len(content),
                tool_name=tool_name,
                source_context=source_context,
                strategy="fallback_truncate",
                error=str(e),
            )
            return await self._finalize_result(
                result,
                start_time,
                note=f"fallback_limit={fallback_limit} error={type(e).__name__}",
            )

    # -------------------------------------------------------------------
    # LLM summarization (migrated from ToolResultSummarizer)
    # -------------------------------------------------------------------

    async def _summarize(
        self,
        tool_name: str,
        result_str: str,
        max_summary_tokens: int = 500,
    ) -> str:
        # Pre-truncate very large results before sending to summarizer
        if len(result_str) > 20000:
            original_len = len(result_str)
            result_str = result_str[:20000] + "\n\n... (truncated)"
            logger.info(
                "[CL] Pre-truncated %s before summarization: %d -> %d chars",
                tool_name,
                original_len,
                len(result_str),
            )

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a data summarization expert. "
                    "Extract only the KEY facts and findings from tool results. "
                    "Be concise but comprehensive. "
                    "Focus on actionable information and important metrics. "
                    "Use bullet points and clear structure."
                ),
            },
            {
                "role": "user",
                "content": self._get_prompt(tool_name, result_str),
            },
        ]

        response = await self.llm_service.get_completion(
            messages=messages,
            model=self._summarization_model,
            temperature=0.3,
            max_tokens=max_summary_tokens,
        )

        summary = response.get("content", "")
        logger.info(
            "[CL] Summarized %s: %d → %d chars",
            tool_name,
            len(result_str),
            len(summary),
        )
        return summary

    # -------------------------------------------------------------------
    # Tool-specific prompts (migrated from ToolResultSummarizer)
    # -------------------------------------------------------------------

    def _get_prompt(self, tool_name: str, result_str: str) -> str:
        if tool_name in ("search_web",):
            return f"""Summarize these web search results. Include:
- Number of results found
- Key findings (2-3 main points)
- Notable sources/domains
- Important dates or statistics

Keep under 300 words.

Search Results:
{result_str}
"""
        elif tool_name in ("gcloud_run_ga4_report", "run_ga4_report"):
            return f"""Summarize this GA4 analytics report. Include:
- Date range analyzed
- Total revenue and key metrics
- Number of data points
- Notable trends or peaks
- Average daily values

Keep under 250 words.

GA4 Report:
{result_str}
"""
        elif tool_name in ("read_file", "file_read"):
            return f"""Summarize this file content. Include:
- File type and structure
- Key functions/sections
- Main purpose or functionality
- Important variables or config

Keep under 200 words.

File Content:
{result_str}
"""
        elif tool_name in ("github_search_repos",):
            return f"""Summarize these GitHub search results. Include:
- Number of repositories found
- Popular repos (stars, forks)
- Main languages/technologies
- Key features or patterns

Keep under 250 words.

GitHub Results:
{result_str}
"""
        elif tool_name in (
            "gcloud_gmail_search_messages",
            "gmail_search_messages",
            "gcloud_gmail_list_messages",
            "gmail_list_messages",
        ):
            return f"""Summarize these email search results. Include:
- Number of emails found
- Key senders and subjects
- Date range
- Main topics or themes
- Important action items
- ALL URL links exactly as full URLs (do not shorten)
- Explicitly list any Upwork links from `primary_upwork_link` / `upwork_links`

Keep under 200 words.

Email Results:
{result_str}
"""
        elif tool_name in (
            "gcloud_gmail_get_message",
            "gmail_get_message",
            "gcloud_gmail_get_thread",
            "gmail_get_thread",
        ):
            return f"""Summarize this email content. Include:
- Sender, subject, and date
- Short summary of the actual message intent
- Any actionable next step
- ALL URL links exactly as full URLs (do not shorten)
- Explicitly call out Upwork links if present

Keep under 220 words.

Email Content:
{result_str}
"""
        elif tool_name in ("gcloud_drive_search_files", "drive_search_files"):
            return f"""Summarize these Drive search results. Include:
- Number of files found
- File types and sizes
- Recent modifications
- Main folders/organization

Keep under 200 words.

Drive Results:
{result_str}
"""
        else:
            return f"""Summarize this {tool_name} result. Include:
- Key findings or data points
- Important metrics or numbers
- Main conclusions
- Notable details

Keep under 300 words.

Tool Result:
{result_str}
"""


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_context_launderer: Optional[ContextLaunderer] = None


def get_context_launderer(llm_service=None) -> ContextLaunderer:
    """Get or create singleton ContextLaunderer instance."""
    global _context_launderer
    if _context_launderer is None:
        _context_launderer = ContextLaunderer(llm_service=llm_service)
        logger.info(
            "[CL] Context launderer initialized with model=%s", settings.fast_model
        )
    return _context_launderer
