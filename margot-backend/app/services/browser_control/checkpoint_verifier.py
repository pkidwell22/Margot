"""
TEACH-007: Checkpoint verification engine.

Verifies ``expect`` clauses against current page state after recorded flow
steps execute.  Each clause type maps to a deterministic check against the
page content / URL / DOM snapshot.

Clause types:
  selector_visible   – DOM element matching descriptor is visible
  value_contains     – Element's value contains string
  value_not_empty    – Element's value is non-empty
  url_contains       – Page URL contains string
  url_changed        – URL differs from checkpoint start
  element_absent     – Selector matches nothing visible
  text_present       – Text appears in accessibility snapshot
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class CheckpointResult:
    """Outcome of verifying a single checkpoint."""

    checkpoint_name: str
    passed: bool
    clause_results: Dict[str, bool]  # clause_type -> passed
    detail: str = ""


@dataclass
class BlockerReport:
    """Structured report when a checkpoint fails after retries are exhausted."""

    blocked_at_checkpoint: str
    expected: Dict[str, Any]
    actual_state: Dict[str, Any]
    retries_exhausted: int
    suggestion: str = ""


def verify_checkpoint(
    checkpoint: Dict[str, Any],
    page_content: str,
    page_url: str,
    *,
    checkpoint_start_url: Optional[str] = None,
    evaluate_fn: Any = None,
) -> CheckpointResult:
    """Verify all ``expect`` clauses of a checkpoint against current state.

    Args:
        checkpoint: Checkpoint dict with ``name``, ``expect``, etc.
        page_content: Current accessibility snapshot text.
        page_url: Current page URL.
        checkpoint_start_url: URL when the checkpoint segment started
            (needed for ``url_changed`` clause).
        evaluate_fn: NOT used synchronously – reserved for future async DOM
            evaluation if needed.

    Returns:
        A :class:`CheckpointResult` with per-clause outcomes.
    """
    name = checkpoint.get("name", "unnamed")
    expect = checkpoint.get("expect") or {}

    if not expect:
        return CheckpointResult(
            checkpoint_name=name,
            passed=True,
            clause_results={},
            detail="no expect clauses",
        )

    clause_results: Dict[str, bool] = {}
    failures: List[str] = []

    for clause_type, clause_value in expect.items():
        passed = _evaluate_clause(
            clause_type, clause_value, page_content, page_url,
            checkpoint_start_url=checkpoint_start_url,
        )
        clause_results[clause_type] = passed
        if not passed:
            failures.append(f"{clause_type}: expected {clause_value!r}")

    all_passed = all(clause_results.values())
    detail = "all clauses passed" if all_passed else "; ".join(failures)

    return CheckpointResult(
        checkpoint_name=name,
        passed=all_passed,
        clause_results=clause_results,
        detail=detail,
    )


def build_blocker_report(
    checkpoint: Dict[str, Any],
    result: CheckpointResult,
    retries: int,
    page_url: str,
    page_content: str,
) -> BlockerReport:
    """Build a structured blocker report for a failed checkpoint."""
    name = checkpoint.get("name", "unnamed")
    expect = checkpoint.get("expect") or {}

    # Extract a brief summary of visible elements for debugging
    content_preview = (page_content or "")[:500]

    suggestion = _generate_suggestion(expect, result.clause_results)

    return BlockerReport(
        blocked_at_checkpoint=name,
        expected=expect,
        actual_state={
            "page_url": page_url,
            "content_preview": content_preview,
        },
        retries_exhausted=retries,
        suggestion=suggestion,
    )


# ---------------------------------------------------------------------------
# Clause evaluators
# ---------------------------------------------------------------------------


def _evaluate_clause(
    clause_type: str,
    clause_value: Any,
    page_content: str,
    page_url: str,
    *,
    checkpoint_start_url: Optional[str] = None,
) -> bool:
    """Dispatch to the appropriate clause evaluator."""
    evaluators = {
        "selector_visible": _eval_selector_visible,
        "value_contains": _eval_value_contains,
        "value_not_empty": _eval_value_not_empty,
        "url_contains": _eval_url_contains,
        "url_changed": _eval_url_changed,
        "element_absent": _eval_element_absent,
        "text_present": _eval_text_present,
    }

    evaluator = evaluators.get(clause_type)
    if evaluator is None:
        logger.warning(f"[CHECKPOINT] Unknown clause type: {clause_type}")
        return False

    return evaluator(
        clause_value, page_content, page_url,
        checkpoint_start_url=checkpoint_start_url,
    )


def _normalize(text: str) -> str:
    """Lowercase + collapse whitespace."""
    return " ".join(text.lower().split())


def _eval_selector_visible(
    clause_value: Any,
    page_content: str,
    page_url: str,
    **kwargs: Any,
) -> bool:
    """Check if text matching a selector descriptor is present in page content.

    ``clause_value`` can be:
      - A string: treated as a label/text to find in the snapshot
      - A dict with keys like ``label``, ``text``, ``ariaLabel``, ``role``
    """
    normalized = _normalize(page_content or "")

    if isinstance(clause_value, str):
        return _normalize(clause_value) in normalized

    if isinstance(clause_value, dict):
        # All specified fields must be present in the snapshot
        for key in ("label", "text", "ariaLabel", "title", "placeholder"):
            val = clause_value.get(key)
            if val and _normalize(val) not in normalized:
                return False
        return True

    return False


def _eval_value_contains(
    clause_value: Any,
    page_content: str,
    page_url: str,
    **kwargs: Any,
) -> bool:
    """Check if the page content contains a specific value string.

    ``clause_value`` should be a string to search for.
    """
    if not isinstance(clause_value, str):
        return False
    return _normalize(clause_value) in _normalize(page_content or "")


def _eval_value_not_empty(
    clause_value: Any,
    page_content: str,
    page_url: str,
    **kwargs: Any,
) -> bool:
    """Check that a labeled field has a non-empty value in the snapshot.

    ``clause_value`` should be a string (label) to locate in the snapshot.
    This is a heuristic: we look for the label followed by non-whitespace content.
    """
    if not isinstance(clause_value, str):
        return False

    label = _normalize(clause_value)
    normalized = _normalize(page_content or "")

    idx = normalized.find(label)
    if idx < 0:
        return False

    # Check that there's content after the label (not just whitespace)
    after = normalized[idx + len(label):].strip()
    return len(after) > 0


def _eval_url_contains(
    clause_value: Any,
    page_content: str,
    page_url: str,
    **kwargs: Any,
) -> bool:
    """Check if the page URL contains a substring."""
    if not isinstance(clause_value, str):
        return False
    return clause_value.lower() in (page_url or "").lower()


def _eval_url_changed(
    clause_value: Any,
    page_content: str,
    page_url: str,
    *,
    checkpoint_start_url: Optional[str] = None,
    **kwargs: Any,
) -> bool:
    """Check that the URL has changed from the checkpoint start URL."""
    if checkpoint_start_url is None:
        # Can't verify without a start URL — pass optimistically
        return True
    return (page_url or "").lower() != checkpoint_start_url.lower()


def _eval_element_absent(
    clause_value: Any,
    page_content: str,
    page_url: str,
    **kwargs: Any,
) -> bool:
    """Check that text matching a selector is NOT present in page content.

    This is the inverse of selector_visible — useful for verifying that
    a modal was closed, an error was dismissed, etc.
    """
    normalized = _normalize(page_content or "")

    if isinstance(clause_value, str):
        return _normalize(clause_value) not in normalized

    if isinstance(clause_value, dict):
        for key in ("label", "text", "ariaLabel", "title"):
            val = clause_value.get(key)
            if val and _normalize(val) in normalized:
                return False
        return True

    return True


def _eval_text_present(
    clause_value: Any,
    page_content: str,
    page_url: str,
    **kwargs: Any,
) -> bool:
    """Check if specific text is present in the page content."""
    if not isinstance(clause_value, str):
        return False
    return _normalize(clause_value) in _normalize(page_content or "")


# ---------------------------------------------------------------------------
# Suggestion generation
# ---------------------------------------------------------------------------


def _generate_suggestion(
    expect: Dict[str, Any],
    clause_results: Dict[str, bool],
) -> str:
    """Generate a human-readable suggestion for failed clauses."""
    failed = [k for k, v in clause_results.items() if not v]
    if not failed:
        return ""

    parts = []
    for clause in failed:
        val = expect.get(clause)
        if clause == "selector_visible":
            parts.append(f"Element '{val}' not found on page. Layout may have changed.")
        elif clause == "text_present":
            parts.append(f"Text '{val}' not visible. Expected content may be missing.")
        elif clause == "url_contains":
            parts.append(f"URL does not contain '{val}'. Navigation may not have completed.")
        elif clause == "url_changed":
            parts.append("URL did not change. Page transition may not have occurred.")
        elif clause == "element_absent":
            parts.append(f"Element '{val}' is still present. It should have been dismissed.")
        elif clause == "value_contains":
            parts.append(f"Value '{val}' not found in page content.")
        elif clause == "value_not_empty":
            parts.append(f"Field '{val}' appears to be empty.")
        else:
            parts.append(f"Clause '{clause}' failed.")

    return " ".join(parts)
