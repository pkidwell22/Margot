"""Adaptive response router for failure diagnoses (LOBSTER3-005).

Maps each FailureDiagnosis.fix_strategy to a concrete action:
update procedure, create procedure, generate skill, flag for review, or no-op.

Pure service layer -- 007 wires orchestration.
"""

import logging
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.failure_diagnosis import FailureDiagnosis
from app.models.memory import ProceduralMemory as ProceduralMemoryModel

logger = logging.getLogger(__name__)

# ── Constants ────────────────────────────────────────────────────────────

MIN_CONFIDENCE = 0.4
DEDUP_SIMILARITY_THRESHOLD = 0.85
MAX_ACTIVE_SKILLS = 18  # leave 2 slots for manual skills


# ── Result ───────────────────────────────────────────────────────────────


@dataclass
class AdaptationResult:
    """Outcome of routing a single diagnosis through the adaptation pipeline."""

    action: str  # updated_procedure | created_procedure | created_skill |
    #   skipped | skill_failed | flagged_for_review | error
    procedure_id: Optional[str] = None
    skill_id: Optional[str] = None
    confidence: float = 0.0
    reason: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


# ── Public entry-point ───────────────────────────────────────────────────


async def adaptation_router(
    diagnosis: FailureDiagnosis,
    db: AsyncSession,
) -> AdaptationResult:
    """Route a diagnosis to the appropriate adaptation handler.

    Gates:
        - Unknown fix_strategy -> skip (mark processed)
        - confidence < MIN_CONFIDENCE -> skip (mark processed)

    On transient/system errors the diagnosis is NOT marked processed
    so 007 can retry on the next cycle.
    """
    strategy = diagnosis.fix_strategy

    # Gate: unknown strategy
    handler = STRATEGY_HANDLERS.get(strategy)
    if handler is None:
        result = AdaptationResult(
            action="skipped",
            reason=f"unknown fix_strategy: {strategy}",
        )
        await _mark_processed(diagnosis, result, db)
        return result

    # Gate: low confidence
    if diagnosis.confidence < MIN_CONFIDENCE:
        result = AdaptationResult(
            action="skipped",
            confidence=diagnosis.confidence,
            reason=f"confidence {diagnosis.confidence} below threshold {MIN_CONFIDENCE}",
        )
        await _mark_processed(diagnosis, result, db)
        return result

    # Dispatch
    try:
        result = await handler(diagnosis, db)
    except Exception as exc:
        logger.exception(
            "Adaptation handler %s failed for diagnosis %s: %s",
            strategy,
            getattr(diagnosis, "id", "?"),
            exc,
        )
        # Transient error -- do NOT mark processed (preserves retry eligibility)
        return AdaptationResult(
            action="error",
            error=str(exc),
        )

    await _mark_processed(diagnosis, result, db)
    return result


# ── Strategy handlers ────────────────────────────────────────────────────


async def _handle_update_procedure(
    diagnosis: FailureDiagnosis,
    db: AsyncSession,
) -> AdaptationResult:
    """Append a fix step to the first consulted procedure."""
    from app.services.memory.procedural import ProceduralMemory

    consulted_ids = await _resolve_consulted_procedures(diagnosis, db)
    if not consulted_ids:
        return AdaptationResult(
            action="skipped",
            reason="no consulted procedure to update",
        )

    procedure = await _load_procedure(str(consulted_ids[0]), db)
    if procedure is None:
        return AdaptationResult(
            action="skipped",
            reason="consulted procedure not found",
        )

    # Append fix step to existing workflow template
    template = dict(procedure.workflow_template or {})
    steps = list(template.get("steps", []))
    steps.append(
        {
            "action": "fix_from_diagnosis",
            "description": diagnosis.suggested_fix or diagnosis.diagnosis_text,
            "added_by": "adaptation_router",
            "added_at": datetime.utcnow().isoformat(),
        }
    )
    template["steps"] = steps

    proc = ProceduralMemory(user_id=procedure.user_id)
    await proc.update_workflow(
        memory_id=str(procedure.id),
        db=db,
        workflow_template=template,
        increment_version=True,
    )

    return AdaptationResult(
        action="updated_procedure",
        procedure_id=str(procedure.id),
        confidence=diagnosis.confidence,
    )


async def _handle_new_procedure(
    diagnosis: FailureDiagnosis,
    db: AsyncSession,
) -> AdaptationResult:
    """Create a new procedural memory from the diagnosis suggested fix."""
    from app.services.memory.procedural import ProceduralMemory

    # Preserve per-user ownership of generated procedures.
    if not diagnosis.user_id or diagnosis.user_id == "system":
        return AdaptationResult(
            action="skipped",
            confidence=diagnosis.confidence,
            reason="cannot create procedure without non-system user_id",
        )

    proc = ProceduralMemory(user_id=diagnosis.user_id)

    # Dedup: check for similar existing procedures
    existing = await proc.retrieve(
        query=diagnosis.diagnosis_text,
        db=db,
        top_k=1,
    )
    if existing and existing[0].get("similarity", 0) >= DEDUP_SIMILARITY_THRESHOLD:
        return AdaptationResult(
            action="skipped",
            reason=f"similar procedure exists: {existing[0]['name']}",
        )

    # Build workflow template from diagnosis
    template = {
        "steps": [
            {
                "action": "apply_fix",
                "description": diagnosis.suggested_fix or diagnosis.diagnosis_text,
            }
        ],
        "source": "failure_diagnosis",
        "root_cause": diagnosis.root_cause_category,
    }

    tags = ["auto-generated", "from-diagnosis"]
    if diagnosis.root_cause_category:
        tags.append(diagnosis.root_cause_category)
    if diagnosis.failing_tool:
        tags.append(diagnosis.failing_tool)

    name = f"auto_fix_{diagnosis.root_cause_category}"
    if diagnosis.failing_tool:
        name += f"_{diagnosis.failing_tool}"

    procedure_id = await proc.create_workflow(
        db=db,
        name=name,
        workflow_template=template,
        description=diagnosis.diagnosis_text,
        tags=tags,
    )

    return AdaptationResult(
        action="created_procedure",
        procedure_id=procedure_id,
        confidence=diagnosis.confidence,
    )


async def _handle_new_skill(
    diagnosis: FailureDiagnosis,
    db: AsyncSession,
) -> AdaptationResult:
    """Trigger skill generation pipeline."""
    from app.services.skill_generator import SkillGenerator

    gen = SkillGenerator()

    # Check skill cap
    current_skills = gen.list_skills()
    if len(current_skills) >= MAX_ACTIVE_SKILLS:
        return AdaptationResult(
            action="skipped",
            reason=f"skill registry near capacity ({len(current_skills)}/{MAX_ACTIVE_SKILLS + 2})",
        )

    description = diagnosis.suggested_fix or diagnosis.diagnosis_text
    result = await gen.create_skill(description=description)

    if not result.get("success"):
        return AdaptationResult(
            action="skill_failed",
            reason=result.get("error", "skill generation failed"),
            confidence=diagnosis.confidence,
        )

    return AdaptationResult(
        action="created_skill",
        skill_id=result.get("skill_name"),
        confidence=diagnosis.confidence,
    )


async def _handle_human_review(
    diagnosis: FailureDiagnosis,
    db: AsyncSession,
) -> AdaptationResult:
    """Log for human review — no automated modifications."""
    logger.info(
        "Diagnosis %s flagged for human review: %s -- %s",
        getattr(diagnosis, "id", "?"),
        diagnosis.fix_strategy,
        diagnosis.diagnosis_text,
    )
    return AdaptationResult(
        action="flagged_for_review",
        confidence=diagnosis.confidence,
        reason=f"{diagnosis.fix_strategy}: {diagnosis.diagnosis_text[:200]}",
    )


async def _handle_no_action(
    diagnosis: FailureDiagnosis,
    db: AsyncSession,
) -> AdaptationResult:
    """Explicit skip — diagnosis requires no adaptation."""
    return AdaptationResult(
        action="skipped",
        confidence=diagnosis.confidence,
        reason="no_action strategy",
    )


# ── Handler dispatch table ───────────────────────────────────────────────

STRATEGY_HANDLERS = {
    "update_procedure": _handle_update_procedure,
    "new_procedure": _handle_new_procedure,
    "new_skill": _handle_new_skill,
    "prompt_update": _handle_human_review,
    "needs_human": _handle_human_review,
    "no_action": _handle_no_action,
}


# ── Internal helpers ─────────────────────────────────────────────────────


async def _resolve_consulted_procedures(
    diagnosis: FailureDiagnosis,
    db: AsyncSession,
) -> list:
    """Resolve consulted procedures for diagnosed turn.

    Primary path: diagnosis.user_message_id -> messages.metadata.
    Fallback path: latest linked TaskTrace.user_message_id in this conversation.
    """
    from app.models.memory import Message
    from app.models.task_trace import TaskTrace

    async def _read_ids_for_message(message_id) -> list:
        if not message_id:
            return []

        stmt = select(Message.meta).where(Message.id == message_id)
        row = await db.execute(stmt)
        result = row.scalar_one_or_none()
        if not result or not isinstance(result, dict):
            return []
        return result.get("consulted_procedure_ids", [])

    # Primary (deterministic per-turn link from diagnosis)
    consulted = await _read_ids_for_message(diagnosis.user_message_id)
    if consulted:
        return consulted

    # Fallback: derive message linkage from latest trace in conversation.
    if not getattr(diagnosis, "conversation_id", None):
        return []

    trace_stmt = select(TaskTrace.user_message_id).where(
        TaskTrace.conversation_id == diagnosis.conversation_id,
        TaskTrace.user_message_id.is_not(None),
    )
    if getattr(diagnosis, "created_at", None):
        trace_stmt = trace_stmt.where(TaskTrace.created_at <= diagnosis.created_at)
    trace_stmt = trace_stmt.order_by(TaskTrace.created_at.desc()).limit(1)
    trace_row = await db.execute(trace_stmt)
    fallback_message_id = trace_row.scalar_one_or_none()
    if fallback_message_id:
        logger.debug(
            "Using TaskTrace fallback message linkage for diagnosis %s",
            getattr(diagnosis, "id", "?"),
        )

    return await _read_ids_for_message(fallback_message_id)


async def _load_procedure(
    procedure_id: str,
    db: AsyncSession,
) -> Optional[ProceduralMemoryModel]:
    """Load a procedure by deterministic ID (not semantic search)."""
    stmt = select(ProceduralMemoryModel).where(ProceduralMemoryModel.id == procedure_id)
    row = await db.execute(stmt)
    return row.scalar_one_or_none()


async def _mark_processed(
    diagnosis: FailureDiagnosis,
    result: AdaptationResult,
    db: AsyncSession,
) -> None:
    """Mark diagnosis as processed and store the adaptation result.

    Only called for success and terminal business-logic skips,
    NOT for transient/system errors (preserves retry eligibility for 007).
    """
    diagnosis.processed = True
    diagnosis.meta = {
        **(diagnosis.meta or {}),
        "adaptation_result": result.to_dict(),
        "processed_at": datetime.utcnow().isoformat(),
    }
    await db.flush()
