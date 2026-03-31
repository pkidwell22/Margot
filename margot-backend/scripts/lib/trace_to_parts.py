"""
Pure reconstruction of metadata.parts from persisted metadata.trace.

Used by the backfill script to generate parts for historical messages.
NOT runtime code -- lives under scripts/lib/ and is only imported by
the backfill script and its tests.

Produces the same rendering semantics as the frontend's legacy fallback
(buildTurnsFromLegacy in legacyAdapter.ts): trace parts before text,
no interleaving. This is a documented limitation for backfilled messages.

See SHIM-003 for the cleanup roadmap.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# Intentional imports of runtime helpers for parity with live-path behavior.
# _repair_reasoning_formatting is private by convention but pure and stable --
# importing avoids duplicating ~50 lines of unicode normalization logic that
# could drift if maintained in two places.
from app.services.trace import _repair_reasoning_formatting  # noqa: PLC2701
from app.services.parts_accumulator import is_meaningful_reasoning


def reconstruct_parts_from_trace(
    trace: Optional[Dict[str, Any]],
    content: str,
) -> List[Dict[str, Any]]:
    """Reconstruct metadata.parts from a persisted trace and message content.

    Ordering semantics (matches frontend buildTurnsFromLegacy fallback):
    - For each step in order:
      1. Coordinator reasoning (if present)
      2. Provider reasoning (if meaningful, after detail extraction + repair)
      3. Tool call parts (in order)
    - After all steps: final text part from content

    Returns empty list for empty content + no trace.
    """
    parts: List[Dict[str, Any]] = []

    steps = (trace or {}).get("steps") or []

    for step in steps:
        step_num = step.get("step", 0)

        # 1. Coordinator reasoning
        reasoning_text = (step.get("reasoning") or "").strip()
        if reasoning_text:
            parts.append({
                "type": "reasoning",
                "text": reasoning_text,
                "source": "coordinator",
                "step": step_num,
            })

        # 2. Provider reasoning (with detail extraction + repair + filter)
        pr = step.get("providerReasoning")
        if pr:
            pr_text = (pr.get("text") or "").strip()
            has_opaque = bool(pr.get("hasOpaque", False))

            # Detail extraction: if text is empty but details exist,
            # extract from reasoning.text and reasoning.summary objects.
            # Matches hydrateTraceEntries.ts repair pass (lines 78-92).
            if not pr_text and pr.get("details"):
                pr_text = _extract_from_details(pr["details"])

            # Legacy formatting repair (idempotent)
            if pr_text:
                pr_text = _repair_reasoning_formatting(pr_text)

            # Meaningfulness filter
            if pr_text and is_meaningful_reasoning(pr_text):
                part: Dict[str, Any] = {
                    "type": "reasoning",
                    "text": pr_text,
                    "source": "provider",
                    "step": step_num,
                }
                if has_opaque:
                    part["hasOpaque"] = True
                parts.append(part)
            elif has_opaque:
                # Opaque-only: empty text but signal encrypted reasoning exists
                parts.append({
                    "type": "reasoning",
                    "text": "",
                    "source": "provider",
                    "step": step_num,
                    "hasOpaque": True,
                })

        # 3. Tool calls
        for tc in step.get("toolCalls", []):
            tool_part: Dict[str, Any] = {
                "type": "tool",
                "callId": tc.get("callId", ""),
                "toolName": tc.get("toolName", ""),
                "displayName": tc.get("displayName", tc.get("toolName", "")),
                "category": tc.get("category", "tool"),
                "status": tc.get("status", "success"),
                "inputSummary": tc.get("inputSummary", ""),
                "step": step_num,
            }
            # Optional fields -- only include if present in the source trace
            for key in ("outputSummary", "outputType", "durationMs", "error", "errorType"):
                if tc.get(key) is not None:
                    tool_part[key] = tc[key]
            parts.append(tool_part)

    # 4. Final text part
    # Use isspace() check (not .strip()) to match PartsAccumulator._flush_text() semantics.
    if content and not content.isspace():
        parts.append({"type": "text", "content": content})

    return parts


def _extract_from_details(details: List[Any]) -> str:
    """Extract readable text from providerReasoning.details[] objects.

    Matches hydrateTraceEntries.ts detail extraction:
    - reasoning.text items joined with space
    - reasoning.summary items joined with newline
    """
    extracted = ""
    for d in details:
        if not isinstance(d, dict):
            continue
        dtype = d.get("type", "")
        if dtype == "reasoning.text" and d.get("text"):
            extracted = f"{extracted} {d['text']}" if extracted else d["text"]
        elif dtype == "reasoning.summary" and d.get("summary"):
            extracted = f"{extracted}\n{d['summary']}" if extracted else d["summary"]
    return extracted.strip()
