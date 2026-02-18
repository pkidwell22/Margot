"""Watch evaluators for heartbeat watch registry (HB-03).

Each evaluator takes a watch definition + tool call infrastructure and returns
an EvalResult indicating whether the watch condition is met.
"""

import hashlib
import json
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Tool allowlist for watches (subset of heartbeat allowlist, minus send_notification)
# ─────────────────────────────────────────────────────────────────────────────

WATCH_ALLOWED_TOOLS = {
    "search_web",
    "gcloud_gmail_search_messages",
    "gcloud_calendar_list_events",
    "gcloud_run_ga4_report",
    "gcloud_search_console_query",
    "github_list_pull_requests",
}

VALID_WATCH_TYPES = {
    "price_below", "price_above", "metric_drop_pct", "custom",
    "uptime_check", "content_change", "github_pr_stale",
}

# ─────────────────────────────────────────────────────────────────────────────
# Price parsing utilities
# ─────────────────────────────────────────────────────────────────────────────

PRICE_PATTERNS = [
    r"(?:USD?|US)\s*\$\s*([\d,]+\.?\d{0,2})",  # USD $123.45
    r"\$\s*([\d,]+\.?\d{0,2})",                  # $123.45
    r"([\d,]+\.\d{2})\b",                         # 123.45 (with cents)
]


def parse_price(text: str, custom_pattern: Optional[str] = None) -> Optional[Decimal]:
    """Extract the first price from text. Returns None if no price found."""
    if not text:
        return None

    patterns = [custom_pattern] if custom_pattern else PRICE_PATTERNS

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            try:
                return Decimal(match.group(1).replace(",", ""))
            except (InvalidOperation, IndexError):
                continue

    return None


def parse_ga4_metric(result_text: str, metric_name: str) -> Optional[Decimal]:
    """Extract a GA4 metric value from tool result text.

    Tries JSON parsing first, falls back to regex.
    """
    if not result_text:
        return None

    # Try JSON parsing
    try:
        data = json.loads(result_text) if isinstance(result_text, str) else result_text
        if isinstance(data, dict):
            # Check for metric_totals key
            totals = data.get("metric_totals") or data.get("totals")
            if isinstance(totals, dict) and metric_name in totals:
                return Decimal(str(totals[metric_name]))
            # Check for content wrapper
            content = data.get("content")
            if isinstance(content, dict):
                totals = content.get("metric_totals") or content.get("totals")
                if isinstance(totals, dict) and metric_name in totals:
                    return Decimal(str(totals[metric_name]))
    except (json.JSONDecodeError, TypeError, InvalidOperation):
        pass

    # Fallback to regex
    text = str(result_text)
    pattern = rf"Total\s+{re.escape(metric_name)}\s*:\s*([\d,]+)"
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        try:
            return Decimal(match.group(1).replace(",", ""))
        except InvalidOperation:
            pass

    return None


# ─────────────────────────────────────────────────────────────────────────────
# EvalResult
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class EvalResult:
    """Result of evaluating a single watch."""
    watch_id: str
    status: str                           # "ok" | "triggered" | "error"
    observed_numeric: Optional[Decimal] = None
    observed_text: Optional[str] = None
    reason: str = ""
    error_transient: bool = False


# ─────────────────────────────────────────────────────────────────────────────
# Base evaluator
# ─────────────────────────────────────────────────────────────────────────────


class WatchEvaluator(ABC):
    """Base class for watch evaluators."""

    @abstractmethod
    async def evaluate(
        self,
        watch_id: str,
        target: Dict[str, Any],
        threshold_numeric: Optional[Decimal],
        threshold_text: Optional[str],
        execute_tool: Any,  # async callable(tool_name, tool_args, user_id) -> dict
        user_id: str,
        prompt_override: Optional[str] = None,
    ) -> EvalResult:
        """Evaluate the watch condition and return a result."""
        ...


# ─────────────────────────────────────────────────────────────────────────────
# Price evaluators
# ─────────────────────────────────────────────────────────────────────────────


class PriceBelowEvaluator(WatchEvaluator):
    """Triggers when observed price is below threshold."""

    async def evaluate(self, watch_id, target, threshold_numeric, threshold_text,
                       execute_tool, user_id, prompt_override=None) -> EvalResult:
        if threshold_numeric is None:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing threshold_numeric for price_below watch",
                error_transient=False,
            )

        query = target.get("query")
        if not query:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing 'query' in target for price watch",
                error_transient=False,
            )

        try:
            result = await execute_tool(
                "search_web", {"query": query, "num_results": 5}, user_id
            )
        except Exception as e:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"Search tool failed: {e}",
                error_transient=True,
            )

        result_text = _extract_text(result)
        custom_pattern = target.get("price_pattern")
        price = parse_price(result_text, custom_pattern)

        if price is None:
            return EvalResult(
                watch_id=watch_id, status="error",
                observed_text=result_text[:200] if result_text else None,
                reason="Could not parse price from search results",
                error_transient=False,
            )

        triggered = price < threshold_numeric
        return EvalResult(
            watch_id=watch_id,
            status="triggered" if triggered else "ok",
            observed_numeric=price,
            observed_text=f"${price}",
            reason=(
                f"Price ${price} is below threshold ${threshold_numeric}"
                if triggered
                else f"Price ${price} is at or above threshold ${threshold_numeric}"
            ),
        )


class PriceAboveEvaluator(WatchEvaluator):
    """Triggers when observed price is above threshold."""

    async def evaluate(self, watch_id, target, threshold_numeric, threshold_text,
                       execute_tool, user_id, prompt_override=None) -> EvalResult:
        if threshold_numeric is None:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing threshold_numeric for price_above watch",
                error_transient=False,
            )

        query = target.get("query")
        if not query:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing 'query' in target for price watch",
                error_transient=False,
            )

        try:
            result = await execute_tool(
                "search_web", {"query": query, "num_results": 5}, user_id
            )
        except Exception as e:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"Search tool failed: {e}",
                error_transient=True,
            )

        result_text = _extract_text(result)
        custom_pattern = target.get("price_pattern")
        price = parse_price(result_text, custom_pattern)

        if price is None:
            return EvalResult(
                watch_id=watch_id, status="error",
                observed_text=result_text[:200] if result_text else None,
                reason="Could not parse price from search results",
                error_transient=False,
            )

        triggered = price > threshold_numeric
        return EvalResult(
            watch_id=watch_id,
            status="triggered" if triggered else "ok",
            observed_numeric=price,
            observed_text=f"${price}",
            reason=(
                f"Price ${price} is above threshold ${threshold_numeric}"
                if triggered
                else f"Price ${price} is at or below threshold ${threshold_numeric}"
            ),
        )


# ─────────────────────────────────────────────────────────────────────────────
# Metric drop evaluator
# ─────────────────────────────────────────────────────────────────────────────


class MetricDropPctEvaluator(WatchEvaluator):
    """Triggers when a GA4 metric drops by more than threshold_numeric percent."""

    async def evaluate(self, watch_id, target, threshold_numeric, threshold_text,
                       execute_tool, user_id, prompt_override=None) -> EvalResult:
        if threshold_numeric is None:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing threshold_numeric for metric_drop_pct watch",
                error_transient=False,
            )

        metric = target.get("metric")
        if not metric:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing 'metric' in target for metric_drop_pct watch",
                error_transient=False,
            )

        compare_days = target.get("compare_days", 7)
        property_id = target.get("property_id")

        today = date.today()
        current_start = today - timedelta(days=compare_days)
        current_end = today - timedelta(days=1)
        prior_start = today - timedelta(days=2 * compare_days)
        prior_end = today - timedelta(days=compare_days + 1)

        base_args = {"metrics": [metric], "dimensions": []}
        if property_id:
            base_args["property_id"] = property_id

        # Fetch current period
        try:
            current_args = {
                **base_args,
                "date_ranges": [
                    {"start_date": str(current_start), "end_date": str(current_end)}
                ],
            }
            current_result = await execute_tool(
                "gcloud_run_ga4_report", current_args, user_id
            )
        except Exception as e:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"GA4 report failed (current period): {e}",
                error_transient=True,
            )

        # Fetch prior period
        try:
            prior_args = {
                **base_args,
                "date_ranges": [
                    {"start_date": str(prior_start), "end_date": str(prior_end)}
                ],
            }
            prior_result = await execute_tool(
                "gcloud_run_ga4_report", prior_args, user_id
            )
        except Exception as e:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"GA4 report failed (prior period): {e}",
                error_transient=True,
            )

        current_val = parse_ga4_metric(_extract_text(current_result), metric)
        prior_val = parse_ga4_metric(_extract_text(prior_result), metric)

        if current_val is None:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"Could not parse {metric} from current period GA4 response",
                error_transient=False,
            )
        if prior_val is None:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"Could not parse {metric} from prior period GA4 response",
                error_transient=False,
            )

        if prior_val == 0:
            drop_pct = Decimal("0")
        else:
            drop_pct = ((prior_val - current_val) / prior_val) * 100

        triggered = drop_pct > threshold_numeric
        return EvalResult(
            watch_id=watch_id,
            status="triggered" if triggered else "ok",
            observed_numeric=drop_pct,
            observed_text=f"{drop_pct:.1f}% drop ({prior_val} -> {current_val})",
            reason=(
                f"{metric} dropped {drop_pct:.1f}% (>{threshold_numeric}% threshold)"
                if triggered
                else f"{metric} drop {drop_pct:.1f}% is within {threshold_numeric}% threshold"
            ),
        )


# ─────────────────────────────────────────────────────────────────────────────
# Custom evaluator
# ─────────────────────────────────────────────────────────────────────────────


class CustomEvaluator(WatchEvaluator):
    """Flexible evaluator supporting numeric comparison, text match, or LLM judge."""

    async def evaluate(self, watch_id, target, threshold_numeric, threshold_text,
                       execute_tool, user_id, prompt_override=None) -> EvalResult:
        tool_name = target.get("tool_name")
        if not tool_name:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing 'tool_name' in target for custom watch",
                error_transient=False,
            )

        if tool_name not in WATCH_ALLOWED_TOOLS:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"Tool '{tool_name}' is not in watch allowlist",
                error_transient=False,
            )

        tool_args = target.get("tool_args", {})
        comparison = target.get("comparison", "numeric_lt")
        extract_pattern = target.get("extract_pattern")

        try:
            result = await execute_tool(tool_name, tool_args, user_id)
        except Exception as e:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"Tool '{tool_name}' failed: {e}",
                error_transient=True,
            )

        result_text = _extract_text(result)

        if comparison in ("numeric_lt", "numeric_gt"):
            if threshold_numeric is None:
                return EvalResult(
                    watch_id=watch_id, status="error",
                    reason=f"Missing threshold_numeric for {comparison} comparison",
                    error_transient=False,
                )

            value = None
            if extract_pattern:
                match = re.search(extract_pattern, result_text or "")
                if match:
                    try:
                        value = Decimal(match.group(1).replace(",", ""))
                    except (InvalidOperation, IndexError):
                        pass
            else:
                # Try to find any number
                value = parse_price(result_text or "")

            if value is None:
                return EvalResult(
                    watch_id=watch_id, status="error",
                    observed_text=result_text[:200] if result_text else None,
                    reason="Could not extract numeric value from tool result",
                    error_transient=False,
                )

            if comparison == "numeric_lt":
                triggered = value < threshold_numeric
            else:
                triggered = value > threshold_numeric

            return EvalResult(
                watch_id=watch_id,
                status="triggered" if triggered else "ok",
                observed_numeric=value,
                observed_text=str(value),
                reason=(
                    f"Value {value} {'<' if comparison == 'numeric_lt' else '>'} "
                    f"threshold {threshold_numeric}"
                    if triggered
                    else f"Value {value} does not meet {comparison} threshold {threshold_numeric}"
                ),
            )

        elif comparison == "text_contains":
            if not threshold_text:
                return EvalResult(
                    watch_id=watch_id, status="error",
                    reason="Missing threshold_text for text_contains comparison",
                    error_transient=False,
                )

            triggered = threshold_text.lower() in (result_text or "").lower()
            return EvalResult(
                watch_id=watch_id,
                status="triggered" if triggered else "ok",
                observed_text=result_text[:200] if result_text else None,
                reason=(
                    f"Text '{threshold_text}' found in result"
                    if triggered
                    else f"Text '{threshold_text}' not found in result"
                ),
            )

        elif comparison == "llm_judge":
            if not prompt_override:
                return EvalResult(
                    watch_id=watch_id, status="error",
                    reason="Missing prompt_override for llm_judge comparison",
                    error_transient=False,
                )

            try:
                from app.services.llm_service import get_llm_service

                llm = get_llm_service()
                truncated = (result_text or "")[:2000]
                messages = [
                    {
                        "role": "system",
                        "content": (
                            "You are a binary classifier. Respond with exactly YES or NO. "
                            "Nothing else."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"{prompt_override}\n\nData:\n{truncated}",
                    },
                ]
                llm_result = await llm.get_completion(messages=messages)
                answer = (llm_result.get("content") or "").strip().upper()
                triggered = answer == "YES"

                return EvalResult(
                    watch_id=watch_id,
                    status="triggered" if triggered else "ok",
                    observed_text=answer,
                    reason=(
                        f"LLM judge responded: {answer}"
                    ),
                )
            except Exception as e:
                return EvalResult(
                    watch_id=watch_id, status="error",
                    reason=f"LLM judge failed: {e}",
                    error_transient=True,
                )

        else:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"Unknown comparison type: {comparison}",
                error_transient=False,
            )


# ─────────────────────────────────────────────────────────────────────────────
# Uptime check evaluator (LOBSTER-08)
# ─────────────────────────────────────────────────────────────────────────────


class UptimeCheckEvaluator(WatchEvaluator):
    """Triggers when a URL is unreachable or returns an unexpected status code."""

    async def evaluate(self, watch_id, target, threshold_numeric, threshold_text,
                       execute_tool, user_id, prompt_override=None) -> EvalResult:
        url = target.get("url")
        if not url:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing 'url' in target for uptime_check watch",
                error_transient=False,
            )

        timeout_seconds = target.get("timeout_seconds", 10)
        expected_status = target.get("expected_status", 200)
        follow_redirects = target.get("follow_redirects", True)

        try:
            import httpx

            async with httpx.AsyncClient(
                follow_redirects=follow_redirects,
                timeout=httpx.Timeout(timeout_seconds),
            ) as client:
                response = await client.get(url)
                actual_status = response.status_code

            if actual_status == expected_status:
                return EvalResult(
                    watch_id=watch_id,
                    status="ok",
                    observed_numeric=Decimal(actual_status),
                    observed_text=f"HTTP {actual_status}",
                    reason=f"{url} returned {actual_status} (expected {expected_status})",
                )
            else:
                return EvalResult(
                    watch_id=watch_id,
                    status="triggered",
                    observed_numeric=Decimal(actual_status),
                    observed_text=f"HTTP {actual_status}",
                    reason=f"{url} returned {actual_status}, expected {expected_status}",
                )

        except Exception as e:
            return EvalResult(
                watch_id=watch_id,
                status="triggered",
                observed_text=str(e)[:200],
                reason=f"{url} is unreachable: {e}",
            )


# ─────────────────────────────────────────────────────────────────────────────
# Content change evaluator (LOBSTER-08)
# ─────────────────────────────────────────────────────────────────────────────


class ContentChangeEvaluator(WatchEvaluator):
    """Triggers when the content of a URL changes from its last observed state."""

    async def evaluate(self, watch_id, target, threshold_numeric, threshold_text,
                       execute_tool, user_id, prompt_override=None) -> EvalResult:
        url = target.get("url")
        if not url:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing 'url' in target for content_change watch",
                error_transient=False,
            )

        selector = target.get("selector")
        ignore_whitespace = target.get("ignore_whitespace", True)
        timeout_seconds = target.get("timeout_seconds", 15)

        try:
            import httpx

            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=httpx.Timeout(timeout_seconds),
            ) as client:
                response = await client.get(url)
                response.raise_for_status()
                body = response.text

        except Exception as e:
            return EvalResult(
                watch_id=watch_id, status="error",
                observed_text=str(e)[:200],
                reason=f"Failed to fetch {url}: {e}",
                error_transient=True,
            )

        # Optional CSS selector extraction
        if selector:
            try:
                from bs4 import BeautifulSoup

                soup = BeautifulSoup(body, "html.parser")
                elements = soup.select(selector)
                body = "\n".join(el.get_text() for el in elements)
            except Exception as e:
                return EvalResult(
                    watch_id=watch_id, status="error",
                    reason=f"CSS selector extraction failed: {e}",
                    error_transient=False,
                )

        if ignore_whitespace:
            body = re.sub(r"\s+", " ", body).strip()

        content_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()

        # threshold_text carries the previous hash (prior_state)
        prior_hash = threshold_text

        if not prior_hash:
            # First run — store baseline, no trigger
            return EvalResult(
                watch_id=watch_id,
                status="ok",
                observed_text=content_hash,
                reason=f"Baseline established for {url}",
            )

        if content_hash == prior_hash:
            return EvalResult(
                watch_id=watch_id,
                status="ok",
                observed_text=content_hash,
                reason=f"No content change detected for {url}",
            )
        else:
            return EvalResult(
                watch_id=watch_id,
                status="triggered",
                observed_text=content_hash,
                reason=f"Content changed for {url} (hash: ...{content_hash[-8:]})",
            )


# ─────────────────────────────────────────────────────────────────────────────
# GitHub PR stale evaluator (LOBSTER-08)
# ─────────────────────────────────────────────────────────────────────────────


class GitHubPRStaleEvaluator(WatchEvaluator):
    """Triggers when a GitHub repository has stale pull requests."""

    async def evaluate(self, watch_id, target, threshold_numeric, threshold_text,
                       execute_tool, user_id, prompt_override=None) -> EvalResult:
        owner = target.get("owner")
        repo = target.get("repo")
        if not owner or not repo:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing 'owner' and/or 'repo' in target for github_pr_stale watch",
                error_transient=False,
            )

        stale_days = target.get("stale_days", 3)

        try:
            result = await execute_tool(
                "github_list_pull_requests",
                {"owner": owner, "repo": repo, "state": "open"},
                user_id,
            )
        except Exception as e:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"GitHub PR list failed: {e}",
                error_transient=True,
            )

        result_text = _extract_text(result)
        stale_prs = _find_stale_prs(result_text, stale_days)

        if not stale_prs:
            return EvalResult(
                watch_id=watch_id,
                status="ok",
                observed_numeric=Decimal(0),
                observed_text="No stale PRs",
                reason=f"No PRs older than {stale_days} days in {owner}/{repo}",
            )
        else:
            pr_list = ", ".join(stale_prs[:5])
            return EvalResult(
                watch_id=watch_id,
                status="triggered",
                observed_numeric=Decimal(len(stale_prs)),
                observed_text=f"{len(stale_prs)} stale PRs: {pr_list}",
                reason=f"{len(stale_prs)} PR(s) older than {stale_days} days in {owner}/{repo}",
            )


def _find_stale_prs(result_text: Optional[str], stale_days: int) -> List[str]:
    """Extract stale PR titles from GitHub tool result."""
    if not result_text:
        return []

    try:
        data = json.loads(result_text) if isinstance(result_text, str) else result_text
    except (json.JSONDecodeError, TypeError):
        return []

    prs = []
    if isinstance(data, dict):
        prs = data.get("pull_requests", data.get("content", []))
        if isinstance(prs, str):
            try:
                prs = json.loads(prs)
            except (json.JSONDecodeError, TypeError):
                return []
    elif isinstance(data, list):
        prs = data

    if not isinstance(prs, list):
        return []

    cutoff = datetime.now(timezone.utc) - timedelta(days=stale_days)
    stale = []
    for pr in prs:
        if not isinstance(pr, dict):
            continue
        created = pr.get("created_at") or pr.get("createdAt")
        title = pr.get("title", f"PR #{pr.get('number', '?')}")
        if created:
            try:
                # Parse ISO 8601
                created_dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                if created_dt < cutoff:
                    stale.append(title)
            except (ValueError, TypeError):
                continue

    return stale


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _extract_text(result: Any) -> Optional[str]:
    """Extract text content from a tool call result (dict or string)."""
    if result is None:
        return None
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        content = result.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, dict):
            return json.dumps(content)
        # Fall back to full JSON
        return json.dumps(result)
    return str(result)


# ─────────────────────────────────────────────────────────────────────────────
# Registry
# ─────────────────────────────────────────────────────────────────────────────

EVALUATOR_REGISTRY: Dict[str, WatchEvaluator] = {
    "price_below": PriceBelowEvaluator(),
    "price_above": PriceAboveEvaluator(),
    "metric_drop_pct": MetricDropPctEvaluator(),
    "custom": CustomEvaluator(),
    "uptime_check": UptimeCheckEvaluator(),
    "content_change": ContentChangeEvaluator(),
    "github_pr_stale": GitHubPRStaleEvaluator(),
}


def get_evaluator(watch_type: str) -> Optional[WatchEvaluator]:
    """Get the evaluator for a given watch type."""
    return EVALUATOR_REGISTRY.get(watch_type)
