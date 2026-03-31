"""Shadow mode comparison telemetry (DCR-004) — migration infrastructure.

Active only when google_tool_runtime_mode = "shadow" (not the default).
Dormant under normal direct-mode operation. Compares subprocess vs direct
results field-by-field with structured logging.
"""

import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def compare_results(
    tool_name: str,
    subprocess_result: dict,
    direct_result: dict,
    subprocess_ms: int,
    direct_ms: int,
) -> dict:
    """Compare subprocess and direct results, emit structured telemetry.

    Returns comparison report dict.
    """
    sub_success = _extract_success(subprocess_result)
    dir_success = _extract_success(direct_result)

    # Parse content JSON for deep comparison
    sub_content = _parse_content(subprocess_result)
    dir_content = _parse_content(direct_result)

    # Field-level comparison
    field_diffs = _compare_fields(sub_content, dir_content)

    report = {
        "tool": tool_name,
        "success_match": sub_success == dir_success,
        "subprocess_success": sub_success,
        "direct_success": dir_success,
        "subprocess_ms": subprocess_ms,
        "direct_ms": direct_ms,
        "latency_delta_ms": direct_ms - subprocess_ms,
        "field_diffs": field_diffs,
        "parity": len(field_diffs) == 0 and sub_success == dir_success,
    }

    # Structured logging for dashboard consumption
    logger.info(
        "[SHADOW_COMPARE] tool=%s parity=%s success_match=%s "
        "sub_ms=%d dir_ms=%d diffs=%d",
        tool_name,
        report["parity"],
        report["success_match"],
        subprocess_ms,
        direct_ms,
        len(field_diffs),
    )

    if field_diffs:
        logger.warning(
            "[SHADOW_COMPARE] field_diffs for %s: %s",
            tool_name,
            json.dumps(field_diffs[:5]),  # limit to first 5
        )

    return report


def _extract_success(result: dict) -> bool:
    """Extract success flag from result."""
    if result.get("success") is not None:
        return result["success"]
    content = result.get("content", "")
    if isinstance(content, str):
        try:
            parsed = json.loads(content)
            return parsed.get("success", True)
        except (json.JSONDecodeError, AttributeError):
            pass
    return True


def _parse_content(result: dict) -> dict:
    """Parse the content field to a dict for comparison."""
    content = result.get("content", "")
    if isinstance(content, str):
        try:
            return json.loads(content)
        except (json.JSONDecodeError, AttributeError):
            return {"_raw": content}
    return content if isinstance(content, dict) else {"_raw": str(content)}


def _compare_fields(sub: dict, dir_result: dict) -> list[dict]:
    """Shallow field comparison between two result dicts."""
    diffs = []
    all_keys = set(sub.keys()) | set(dir_result.keys())

    for key in sorted(all_keys):
        if key.startswith("_"):
            continue
        sub_val = sub.get(key)
        dir_val = dir_result.get(key)
        if sub_val != dir_val:
            diffs.append(
                {
                    "field": key,
                    "subprocess": _summarize(sub_val),
                    "direct": _summarize(dir_val),
                }
            )
    return diffs


def _summarize(val) -> str:
    """Summarize a value for logging (truncate large values)."""
    s = str(val)
    return s[:200] + "..." if len(s) > 200 else s
