"""Best-effort audit logging for learning-pipeline decisions (LOBSTER3-006).

Audit writes must never crash the pipeline.  All public helpers swallow
exceptions and log warnings so that ``_mark_processed`` has already
completed by the time audit runs.
"""

import logging
from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.learning_audit_log import LearningAuditLog
from app.services.learning.config import AuditAction, GateName

logger = logging.getLogger(__name__)


async def log_learning_decision(
    db: AsyncSession,
    diagnosis_id: Optional[UUID] = None,
    action: Optional[AuditAction] = None,
    gate_that_stopped: Optional[GateName] = None,
    reason: Optional[str] = None,
    artifact_type: Optional[str] = None,
    artifact_id: Optional[UUID] = None,
    confidence: Optional[float] = None,
    conversation_id: Optional[UUID] = None,
    user_id: Optional[str] = None,
    extra_meta: Optional[dict] = None,
) -> None:
    """Write a single audit row.  Best-effort — never raises."""
    try:
        row = LearningAuditLog(
            diagnosis_id=diagnosis_id,
            conversation_id=conversation_id,
            user_id=user_id,
            action=action.value if action else "unknown",
            gate_that_stopped=gate_that_stopped.value if gate_that_stopped else None,
            reason=reason,
            artifact_type=artifact_type,
            artifact_id=artifact_id,
            confidence=confidence,
            meta=extra_meta,
        )
        db.add(row)
        await db.flush()
    except Exception:
        logger.warning(
            "Failed to write learning audit row (diagnosis_id=%s, action=%s)",
            diagnosis_id,
            action.value if action else "unknown",
            exc_info=True,
        )
