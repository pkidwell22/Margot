"""Watch evaluators for heartbeat watch registry (HB-03).

Each evaluator takes a watch definition + tool call infrastructure and returns
an EvalResult indicating whether the watch condition is met.
"""

import json
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional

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

VALID_WATCH_TYPES = {"price_below", "price_above", "metric_drop_pct", "custom"}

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
}


def get_evaluator(watch_type: str) -> Optional[WatchEvaluator]:
    """Get the evaluator for a given watch type."""
    return EVALUATOR_REGISTRY.get(watch_type)
