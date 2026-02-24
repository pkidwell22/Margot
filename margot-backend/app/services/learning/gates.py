"""Learning quality gates (LOBSTER3-006).

Each gate is a standalone function returning ``(passed, reason)``.
The pipeline in ``adaptation_router()`` calls them in order:
G1 confidence -> G2 noise -> G3 rate-limit -> G4 dedup.
G5 (template validation) runs inside ``_handle_new_procedure``.
"""

import difflib
import logging
from datetime import datetime, timedelta
from typing import Tuple

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.failure_diagnosis import FailureDiagnosis
from app.models.learning_audit_log import LearningAuditLog
from app.services.learning.config import AuditAction, LearningConfig

logger = logging.getLogger(__name__)


def _utcnow_naive() -> datetime:
    """Return UTC now as a naive datetime for TIMESTAMP WITHOUT TIME ZONE columns."""
    return datetime.utcnow()


# ── G1: Confidence gate ─────────────────────────────────────────────────


def check_confidence(
    diagnosis,
    config: LearningConfig,
) -> Tuple[bool, str]:
    """Block diagnoses whose confidence is below the strategy-specific threshold."""
    strategy = getattr(diagnosis, "fix_strategy", None)
    confidence = getattr(diagnosis, "confidence", 0.0)

    # Strategy-specific thresholds
    threshold_map = {
        "new_procedure": config.min_confidence_new_procedure,
        "update_procedure": config.min_confidence_update_procedure,
        "new_skill": config.min_confidence_new_skill,
    }
    threshold = threshold_map.get(strategy, config.min_diagnosis_confidence)

    if confidence < threshold:
        return (
            False,
            f"confidence {confidence} below threshold {threshold} for {strategy}",
        )
    return (True, "")


# ── G2: Noise filter ────────────────────────────────────────────────────


async def check_noise_filter(
    diagnosis,
    db: AsyncSession,
    config: LearningConfig,
) -> Tuple[bool, str]:
    """Require repeated similar failures before learning.

    Count includes the current diagnosis (already persisted by 004).
    Transient categories require ``max(min_failures, 3)`` occurrences.
    Counts are **per-user** to prevent cross-user contamination.
    """
    user_id = getattr(diagnosis, "user_id", None)
    category = getattr(diagnosis, "root_cause_category", None)
    tool = getattr(diagnosis, "failing_tool", None)

    cutoff = _utcnow_naive() - timedelta(
        hours=config.transient_error_cooldown_hours,
    )

    conditions = [
        FailureDiagnosis.user_id == user_id,
        FailureDiagnosis.root_cause_category == category,
        FailureDiagnosis.created_at >= cutoff,
    ]
    if tool:
        conditions.append(FailureDiagnosis.failing_tool == tool)
    else:
        conditions.append(FailureDiagnosis.failing_tool.is_(None))

    stmt = select(func.count()).select_from(FailureDiagnosis).where(and_(*conditions))
    row = await db.execute(stmt)
    count = row.scalar() or 0

    required = config.min_failures_before_learning
    if category in config.transient_categories:
        required = max(required, 3)

    if count < required:
        return (
            False,
            f"only {count}/{required} similar failures in {config.transient_error_cooldown_hours}h window",
        )
    return (True, "")


# ── G3: Rate limits ─────────────────────────────────────────────────────


async def check_rate_limits(
    diagnosis,
    db: AsyncSession,
    config: LearningConfig,
) -> Tuple[bool, str]:
    """Enforce daily and per-conversation creation caps.

    Scope policy:
    - Procedures: per-user
    - Skills: global (shared registry)
    - Conversation cap: per-conversation (inherently per-user)
    """
    strategy = getattr(diagnosis, "fix_strategy", None)
    user_id = getattr(diagnosis, "user_id", None)
    conversation_id = getattr(diagnosis, "conversation_id", None)

    midnight_utc = _utcnow_naive().replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )

    # Per-conversation cap (any creation/update action)
    if conversation_id:
        creation_actions = (
            AuditAction.CREATED_PROCEDURE.value,
            AuditAction.UPDATED_PROCEDURE.value,
            AuditAction.CREATED_SKILL.value,
        )
        conv_stmt = (
            select(func.count())
            .select_from(LearningAuditLog)
            .where(
                LearningAuditLog.conversation_id == conversation_id,
                LearningAuditLog.action.in_(creation_actions),
            )
        )
        conv_row = await db.execute(conv_stmt)
        conv_count = conv_row.scalar() or 0
        if conv_count >= config.max_adaptations_per_conversation:
            return (
                False,
                f"conversation adaptation limit reached ({conv_count}/{config.max_adaptations_per_conversation})",
            )

    # Strategy-specific daily caps
    if strategy == "new_procedure":
        # Per-user daily procedure cap
        proc_stmt = (
            select(func.count())
            .select_from(LearningAuditLog)
            .where(
                LearningAuditLog.user_id == user_id,
                LearningAuditLog.action == AuditAction.CREATED_PROCEDURE.value,
                LearningAuditLog.created_at >= midnight_utc,
            )
        )
        proc_row = await db.execute(proc_stmt)
        proc_count = proc_row.scalar() or 0
        if proc_count >= config.max_procedures_per_day:
            return (
                False,
                f"daily procedure limit reached ({proc_count}/{config.max_procedures_per_day})",
            )

    elif strategy == "new_skill":
        # Global daily skill cap (shared registry)
        skill_stmt = (
            select(func.count())
            .select_from(LearningAuditLog)
            .where(
                LearningAuditLog.action == AuditAction.CREATED_SKILL.value,
                LearningAuditLog.created_at >= midnight_utc,
            )
        )
        skill_row = await db.execute(skill_stmt)
        skill_count = skill_row.scalar() or 0
        if skill_count >= config.max_skills_per_day:
            return (
                False,
                f"daily skill limit reached ({skill_count}/{config.max_skills_per_day})",
            )

    return (True, "")


# ── G4: Dedup ───────────────────────────────────────────────────────────


async def check_dedup(
    diagnosis,
    db: AsyncSession,
    config: LearningConfig,
) -> Tuple[bool, str]:
    """Block duplicate procedures or skills.

    - new_procedure: vector similarity via ProceduralMemory.retrieve() (per-user)
    - new_skill: text similarity via difflib against shared skill registry (global)
    - update_procedure / others: always pass
    """
    strategy = getattr(diagnosis, "fix_strategy", None)

    if strategy == "new_procedure":
        return await _check_procedure_dedup(diagnosis, db, config)
    elif strategy == "new_skill":
        return _check_skill_dedup(diagnosis, config)
    return (True, "")


async def _check_procedure_dedup(
    diagnosis,
    db: AsyncSession,
    config: LearningConfig,
) -> Tuple[bool, str]:
    from app.services.memory.procedural import ProceduralMemory

    user_id = getattr(diagnosis, "user_id", None)
    if not user_id:
        return (True, "")

    proc = ProceduralMemory(user_id=user_id)
    existing = await proc.retrieve(
        query=diagnosis.diagnosis_text,
        db=db,
        top_k=1,
    )
    if existing:
        sim = existing[0].get("similarity", 0)
        if sim >= config.procedure_similarity_threshold:
            return (
                False,
                f"similar procedure exists: {existing[0].get('name', '?')} (sim: {sim:.2f})",
            )
    return (True, "")


def _check_skill_dedup(
    diagnosis,
    config: LearningConfig,
) -> Tuple[bool, str]:
    from app.services.skill_generator import SkillGenerator

    gen = SkillGenerator()
    all_skills = gen.get_all_skills()

    description = getattr(diagnosis, "suggested_fix", None) or getattr(
        diagnosis, "diagnosis_text", ""
    )

    for name, meta in all_skills.items():
        existing_desc = meta.get("description", "")
        if not existing_desc:
            continue
        ratio = difflib.SequenceMatcher(None, description, existing_desc).ratio()
        if ratio >= config.skill_similarity_threshold:
            return (
                False,
                f"similar skill exists: {name} (sim: {ratio:.2f})",
            )
    return (True, "")


# ── G5: Template validation ─────────────────────────────────────────────


def validate_workflow_template(
    template,
    config: LearningConfig,
) -> Tuple[bool, str]:
    """Validate a workflow template before persistence.

    Called inside ``_handle_new_procedure`` BEFORE ``create_workflow()``.
    """
    if not isinstance(template, dict):
        return (False, "template is not a dict")

    steps = template.get("steps")
    if not steps:
        return (False, "template has no steps")

    if not isinstance(steps, list):
        return (False, "template steps is not a list")

    if len(steps) > config.max_workflow_steps:
        return (
            False,
            f"template has {len(steps)} steps, max is {config.max_workflow_steps}",
        )

    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            return (False, f"step {i} is not a dict")
        if "tool" not in step and "action" not in step:
            return (False, f"step {i} missing 'tool' or 'action' key")

    return (True, "")
