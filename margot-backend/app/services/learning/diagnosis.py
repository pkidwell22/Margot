"""Automatic failure diagnosis for conversations based on task traces.

Analyzes failed/partial conversation traces via LLM to classify root causes
and suggest fix strategies.  Pure service layer — no orchestration hooks.

LOBSTER3-004
"""

import json
import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.task_trace import TaskTrace

from app.models.failure_diagnosis import FailureDiagnosis

logger = logging.getLogger(__name__)

ROOT_CAUSE_CATEGORIES = {
    "wrong_tool",
    "missing_tool",
    "bad_arguments",
    "api_error",
    "auth_failure",
    "data_not_found",
    "summarizer_loss",
    "context_overflow",
    "hallucination",
    "sequence_error",
}

FIX_STRATEGIES = {
    "new_procedure",
    "update_procedure",
    "new_skill",
    "prompt_update",
    "no_action",
    "needs_human",
}


def format_traces_for_diagnosis(traces: list["TaskTrace"]) -> str:
    """Compact trace summary for LLM diagnosis prompt.

    Format per trace:
        ``[step N] tool_name(args_truncated) -> outcome: error_or_summary``
    Caps at 20 traces to bound token cost.
    """
    lines: list[str] = []
    for t in traces[:20]:
        iteration = getattr(t, "iteration", None)
        step = f"[step {iteration}] " if iteration is not None else ""

        args_raw = getattr(t, "tool_arguments", None) or {}
        args_str = json.dumps(args_raw) if args_raw else ""
        if len(args_str) > 200:
            args_str = args_str[:200] + "..."

        outcome = getattr(t, "outcome", "unknown")

        error = getattr(t, "error_message", None)
        summary = getattr(t, "result_summary", None)
        detail = error or summary or ""
        if len(detail) > 150:
            detail = detail[:150] + "..."

        duration = getattr(t, "duration_ms", None)
        dur_str = f" ({duration}ms)" if duration is not None else ""

        lines.append(
            f"{step}{t.tool_name}({args_str}) -> {outcome}: {detail}{dur_str}"
        )

    if len(traces) > 20:
        lines.append(f"... and {len(traces) - 20} more traces")
    return "\n".join(lines)


async def diagnose_failure(
    conversation_id,
    traces: list["TaskTrace"],
    user_query: str,
    final_response: str,
    db,
) -> FailureDiagnosis:
    """Diagnose why a conversation failed and persist the result.

    On LLM/parse failures a low-confidence fallback row is persisted.
    On DB write failures the exception is re-raised.
    """
    from app.config import settings
    from app.services.llm_service import get_llm_service

    # Derive user_id: first non-"system" from traces
    user_id = "system"
    for t in traces:
        tid = getattr(t, "user_id", None)
        if tid and tid != "system":
            user_id = tid
            break

    # Derive user_message_id: first non-None from traces
    user_message_id = None
    for t in traces:
        umid = getattr(t, "user_message_id", None)
        if umid is not None:
            user_message_id = umid
            break

    trace_summary = format_traces_for_diagnosis(traces)

    system_msg = (
        "You are diagnosing why an AI assistant conversation failed.\n"
        "Analyze the tool execution traces and classify the root cause.\n\n"
        "Respond with ONLY a JSON object (no markdown, no explanation):\n"
        "{\n"
        '  "root_cause_category": one of: wrong_tool, missing_tool, '
        "bad_arguments, api_error, auth_failure, data_not_found, "
        "summarizer_loss, context_overflow, hallucination, sequence_error\n"
        '  "failing_tool": tool name that failed (or null),\n'
        '  "failing_step": step number (or null),\n'
        '  "diagnosis": brief explanation of why this failed,\n'
        '  "suggested_fix": what should change to prevent this,\n'
        '  "fix_strategy": one of: new_procedure, update_procedure, '
        "new_skill, prompt_update, no_action, needs_human\n"
        '  "confidence": 0.0 to 1.0\n'
        "}"
    )

    user_msg = (
        f"User query: {user_query}\n\n"
        f"Tool execution traces:\n{trace_summary}\n\n"
        f"Final assistant response (first 500 chars):\n"
        f"{final_response[:500]}"
    )

    fast_model = settings.fast_model
    if "/" not in fast_model:
        fast_model = f"openai/{fast_model}"

    try:
        llm = get_llm_service()
        result = await llm.get_completion(
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            model=fast_model,
            temperature=0.1,
            max_tokens=500,
        )
        raw = result.get("content", "")
        parsed = _parse_json(raw)
    except Exception as exc:
        logger.exception("LLM diagnosis call failed: %s", exc)
        parsed = None

    if parsed is None:
        # Fallback diagnosis
        diagnosis = FailureDiagnosis(
            conversation_id=conversation_id,
            user_id=user_id,
            user_message_id=user_message_id,
            root_cause_category="api_error",
            diagnosis_text="Diagnosis failed: could not parse LLM response",
            fix_strategy="needs_human",
            confidence=0.1,
        )
    else:
        root_cause = parsed.get("root_cause_category", "api_error")
        if root_cause not in ROOT_CAUSE_CATEGORIES:
            root_cause = "api_error"

        fix_strategy = parsed.get("fix_strategy", "needs_human")
        if fix_strategy not in FIX_STRATEGIES:
            fix_strategy = "needs_human"

        confidence = parsed.get("confidence", 0.5)
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.5
        confidence = max(0.0, min(1.0, confidence))

        diagnosis = FailureDiagnosis(
            conversation_id=conversation_id,
            user_id=user_id,
            user_message_id=user_message_id,
            root_cause_category=root_cause,
            failing_tool=parsed.get("failing_tool"),
            failing_step=parsed.get("failing_step"),
            diagnosis_text=parsed.get("diagnosis", "No diagnosis provided"),
            suggested_fix=parsed.get("suggested_fix"),
            fix_strategy=fix_strategy,
            confidence=confidence,
        )

    # Persist — let DB exceptions surface to caller
    db.add(diagnosis)
    await db.flush()

    return diagnosis


def _parse_json(raw: str) -> dict | None:
    """Extract first JSON object from raw LLM output."""
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None
