"""Outcome classification for conversations based on task traces.

Classifies a conversation's outcome (SUCCESS, PARTIAL, FAILURE, ABANDONED,
INFORMATIONAL) using heuristics first, falling back to an LLM for ambiguous
cases.  Pure service layer — no orchestration hooks.

LOBSTER3-003
"""

import json
import logging
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.task_trace import TaskTrace

logger = logging.getLogger(__name__)


class ConversationOutcome(str, Enum):
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILURE = "FAILURE"
    ABANDONED = "ABANDONED"
    INFORMATIONAL = "INFORMATIONAL"


def format_traces_for_classification(traces: list["TaskTrace"]) -> str:
    """Compact trace summary for LLM classification prompt.

    Format per trace: ``tool_name -> outcome (duration_ms)``
    Caps at 20 traces to bound token cost.
    """
    lines: list[str] = []
    for t in traces[:20]:
        duration = f" ({t.duration_ms}ms)" if t.duration_ms is not None else ""
        lines.append(f"{t.tool_name} -> {t.outcome}{duration}")
    if len(traces) > 20:
        lines.append(f"... and {len(traces) - 20} more traces")
    return "\n".join(lines)


async def classify_conversation_outcome(
    traces: list["TaskTrace"],
    final_response: str,
    user_query: str,
) -> ConversationOutcome:
    """Classify a conversation's outcome from its traces.

    Phase 1 — heuristic (free):
      - No traces -> INFORMATIONAL
      - 0 errors AND >= 70% success -> SUCCESS
      - >= 50% errors -> FAILURE

    Phase 2 — LLM fallback for ambiguous cases.
    """
    # Phase 1: heuristic
    if not traces:
        return ConversationOutcome.INFORMATIONAL

    total = len(traces)
    success_count = sum(1 for t in traces if t.outcome == "success")
    error_count = sum(1 for t in traces if t.outcome == "error")

    success_ratio = success_count / total
    error_ratio = error_count / total

    if error_count == 0 and success_ratio >= 0.7:
        return ConversationOutcome.SUCCESS

    if error_ratio >= 0.5:
        return ConversationOutcome.FAILURE

    # Phase 2: LLM fallback for ambiguous cases
    return await _llm_classify(traces, final_response, user_query)


async def _llm_classify(
    traces: list["TaskTrace"],
    final_response: str,
    user_query: str,
) -> ConversationOutcome:
    """LLM fallback classification for ambiguous outcomes."""
    from app.config import settings
    from app.services.llm_service import get_llm_service

    trace_summary = format_traces_for_classification(traces)

    prompt = (
        "You are classifying the outcome of an AI assistant conversation.\n\n"
        f"User query: {user_query}\n\n"
        f"Tool execution traces:\n{trace_summary}\n\n"
        f"Final assistant response (first 500 chars):\n{final_response[:500]}\n\n"
        "Classify this conversation as exactly ONE of:\n"
        "- SUCCESS: The user's request was fully completed\n"
        "- PARTIAL: The request was partially completed\n"
        "- FAILURE: The request failed to complete\n"
        "- ABANDONED: The user abandoned the conversation mid-flow\n\n"
        "Respond with ONLY the classification word, nothing else."
    )

    fast_model = settings.fast_model
    if "/" not in fast_model:
        fast_model = f"openai/{fast_model}"

    try:
        llm = get_llm_service()
        result = await llm.get_completion(
            messages=[{"role": "user", "content": prompt}],
            model=fast_model,
            temperature=0.0,
            max_tokens=10,
        )
        raw = result.get("content", "").strip().upper()

        valid = {"SUCCESS", "PARTIAL", "FAILURE", "ABANDONED"}
        if raw in valid:
            return ConversationOutcome(raw)

        logger.warning("LLM returned unparseable outcome %r, defaulting to PARTIAL", raw)
        return ConversationOutcome.PARTIAL

    except Exception:
        logger.exception("LLM outcome classification failed, defaulting to PARTIAL")
        return ConversationOutcome.PARTIAL
