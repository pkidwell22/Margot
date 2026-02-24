"""Procedural feedback loop and novel workflow creation from traces.

Closes the feedback loop: after a conversation is classified, update
procedural memory success rates for consulted procedures and optionally
create new procedural memories from novel tool sequences.

Pure service layer — 007 owns orchestration.

LOBSTER3-003
"""

import json
import logging
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from .outcome import ConversationOutcome

if TYPE_CHECKING:
    from app.models.task_trace import TaskTrace

logger = logging.getLogger(__name__)


async def update_procedural_feedback(
    conversation_id: UUID,
    outcome: ConversationOutcome,
    consulted_procedures: list[UUID],
    db: AsyncSession,
) -> None:
    """Update success metrics for consulted procedural memories.

    - SUCCESS or PARTIAL -> record_usage(success=True)
    - FAILURE -> record_usage(success=False)
    - INFORMATIONAL or ABANDONED -> no-op
    """
    if outcome in (ConversationOutcome.INFORMATIONAL, ConversationOutcome.ABANDONED):
        return

    if not consulted_procedures:
        return

    from app.services.memory.procedural import ProceduralMemory

    success = outcome in (ConversationOutcome.SUCCESS, ConversationOutcome.PARTIAL)
    proc = ProceduralMemory(user_id=None)

    for procedure_id in consulted_procedures:
        try:
            await proc.record_usage(
                memory_id=str(procedure_id),
                db=db,
                success=success,
            )
        except Exception:
            logger.exception(
                "Failed to record usage for procedure %s", procedure_id
            )


async def maybe_create_procedural_memory(
    traces: list["TaskTrace"],
    outcome: ConversationOutcome,
    user_query: str,
    consulted_procedures: list[UUID],
    db: AsyncSession,
    user_id: str,
) -> Optional[str]:
    """Create a new procedural memory if the conversation reveals a novel workflow.

    Gates (all must pass):
      0. user_id is valid (not "system" or empty)
      1. outcome == SUCCESS
      2. >= 3 successful traces
      3. No consulted procedures (avoids duplicate workflows)

    Returns the new workflow ID or None.
    """
    # Gate 0: user_id validation
    if not user_id or user_id == "system":
        logger.warning(
            "Skipping workflow creation: invalid user_id %r", user_id
        )
        return None

    # Gate 1: only create from successful conversations
    if outcome != ConversationOutcome.SUCCESS:
        return None

    # Gate 2: need at least 3 successful traces
    successful_traces = [t for t in traces if t.outcome == "success"]
    if len(successful_traces) < 3:
        return None

    # Gate 3: skip if we already had matching procedures
    if consulted_procedures:
        return None

    # LLM extraction
    template = await extract_workflow_template(traces, user_query)
    if template is None:
        return None

    # Confidence gate
    confidence = template.get("confidence", 0.0)
    if confidence < 0.6:
        logger.debug(
            "Workflow confidence %.2f below threshold, skipping", confidence
        )
        return None

    # Create the workflow
    from app.services.memory.procedural import ProceduralMemory

    tags = template.get("tags", [])
    # Ensure auto-generation markers
    for marker in ("auto-generated", "trace-based"):
        if marker not in tags:
            tags.append(marker)

    proc = ProceduralMemory(user_id=user_id)
    workflow_id = await proc.create_workflow(
        db=db,
        name=template["name"],
        description=template.get("description", ""),
        workflow_template={"steps": template.get("template", [])},
        tags=tags,
    )

    logger.info(
        "Created trace-based procedural memory %s for user %s",
        workflow_id,
        user_id,
    )
    return workflow_id


async def extract_workflow_template(
    traces: list["TaskTrace"],
    user_query: str,
) -> Optional[dict]:
    """Extract a workflow template from traces via LLM.

    Returns {name, description, template, tags, confidence} or None.
    """
    from app.config import settings
    from app.services.llm_service import get_llm_service

    # Format traces as tool sequence
    trace_lines: list[str] = []
    for t in traces[:20]:
        args_summary = ""
        if t.tool_arguments:
            try:
                args_summary = json.dumps(t.tool_arguments, default=str)[:200]
            except (TypeError, ValueError):
                args_summary = str(t.tool_arguments)[:200]
        result_summary = (t.result_summary or "")[:150]
        trace_lines.append(
            f"- {t.tool_name}({args_summary}) -> {t.outcome}: {result_summary}"
        )

    traces_text = "\n".join(trace_lines)

    prompt = (
        "Analyze this tool execution sequence and extract a reusable workflow template.\n\n"
        f"User intent: {user_query}\n\n"
        f"Tool sequence:\n{traces_text}\n\n"
        "If this represents a repeatable workflow pattern, respond with JSON:\n"
        "{\n"
        '  "name": "short workflow name",\n'
        '  "description": "what this workflow accomplishes",\n'
        '  "template": ["step 1 description", "step 2 description", ...],\n'
        '  "tags": ["tag1", "tag2"],\n'
        '  "confidence": 0.0 to 1.0\n'
        "}\n\n"
        "If this is NOT a repeatable pattern, respond with: {\"confidence\": 0.0}\n"
        "Respond with ONLY valid JSON."
    )

    fast_model = settings.fast_model
    if "/" not in fast_model:
        fast_model = f"openai/{fast_model}"

    try:
        llm = get_llm_service()
        result = await llm.get_completion(
            messages=[{"role": "user", "content": prompt}],
            model=fast_model,
            temperature=0.3,
            max_tokens=500,
        )
        raw = result.get("content", "").strip()

        # Find JSON bounds
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start == -1 or end == 0:
            logger.warning("No JSON found in workflow extraction response")
            return None

        parsed = json.loads(raw[start:end])

        # Validate required fields for non-trivial responses
        if parsed.get("confidence", 0.0) < 0.1:
            return None

        if not parsed.get("name"):
            return None

        return parsed

    except (json.JSONDecodeError, KeyError):
        logger.warning("Failed to parse workflow extraction response")
        return None
    except Exception:
        logger.exception("Workflow extraction LLM call failed")
        return None
