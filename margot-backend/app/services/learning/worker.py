"""
LOBSTER3-007: DiagnosisWorker — background worker that wires the learning loop.

Lifecycle: Started in app lifespan startup, stopped in shutdown.
Receives notifications when traces are flushed, processes them through
the full pipeline: classify → feedback → diagnose → adapt.
"""

import asyncio
import json
import logging
import traceback
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, text

from app.database import get_db_session
from app.models.task_trace import TaskTrace
from app.models.memory import Message
from app.services.learning.outcome import classify_conversation_outcome, ConversationOutcome
from app.services.learning.feedback import update_procedural_feedback, maybe_create_procedural_memory
from app.services.learning.diagnosis import diagnose_failure
from app.services.learning.adaptation import adaptation_router
from app.services.learning.audit import log_learning_decision
from app.services.learning.config import LEARNING_CONFIG, AuditAction
from app.services.learning.monitoring import increment

logger = logging.getLogger(__name__)

MAX_TRACES = 20
MAX_RETRIES = 3
DEBOUNCE_SECONDS = 5
STARTUP_CATCHUP_LIMIT = 100


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

async def get_traces_for_conversation(
    conversation_id: UUID, db
) -> list[TaskTrace]:
    """Fetch all traces for a conversation, ordered by created_at."""
    stmt = (
        select(TaskTrace)
        .where(TaskTrace.conversation_id == conversation_id)
        .order_by(TaskTrace.created_at.asc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_conversation_bookends(
    conversation_id: UUID, db
) -> tuple[str, str]:
    """Return (first_user_message, last_assistant_message) for a conversation."""
    # First user message
    stmt_user = (
        select(Message.content)
        .where(
            Message.conversation_id == conversation_id,
            Message.role == "user",
        )
        .order_by(Message.created_at.asc())
        .limit(1)
    )
    row = await db.execute(stmt_user)
    user_query = row.scalar_one_or_none() or ""

    # Last assistant message
    stmt_asst = (
        select(Message.content)
        .where(
            Message.conversation_id == conversation_id,
            Message.role == "assistant",
        )
        .order_by(Message.created_at.desc())
        .limit(1)
    )
    row = await db.execute(stmt_asst)
    final_response = row.scalar_one_or_none() or ""

    return user_query, final_response


async def get_consulted_procedures_for_traces(
    traces: list[TaskTrace], db
) -> list[UUID]:
    """Union of consulted procedure IDs across all user_message_ids in traces."""
    message_ids = {
        t.user_message_id for t in traces if t.user_message_id is not None
    }
    if not message_ids:
        return []

    stmt = select(Message.meta).where(Message.id.in_(message_ids))
    result = await db.execute(stmt)
    rows = result.scalars().all()

    seen: set[str] = set()
    consulted: list[UUID] = []
    for meta in rows:
        if not isinstance(meta, dict):
            continue
        for pid in meta.get("consulted_procedure_ids", []):
            pid_str = str(pid)
            if pid_str not in seen:
                seen.add(pid_str)
                consulted.append(UUID(pid_str) if isinstance(pid, str) else pid)
    return consulted


def truncate_traces_for_diagnosis(
    traces: list[TaskTrace], max_traces: int = MAX_TRACES
) -> list[TaskTrace]:
    """Prioritize error traces, fill remainder with successes."""
    errors = [t for t in traces if t.outcome in ("error", "empty", "partial")]
    successes = [t for t in traces if t.outcome not in ("error", "empty", "partial")]

    if len(errors) >= max_traces:
        return errors[:max_traces]
    remaining = max_traces - len(errors)
    return errors + successes[:remaining]


# ---------------------------------------------------------------------------
# DiagnosisWorker
# ---------------------------------------------------------------------------

class DiagnosisWorker:
    """Background worker that processes flushed traces through the learning pipeline."""

    def __init__(self):
        self._trigger: asyncio.Event = asyncio.Event()
        self._pending_conversations: set[UUID] = set()
        self._in_flight: set[UUID] = set()
        self._running: bool = False
        self._task: asyncio.Task | None = None
        self._retry_counts: dict[UUID, int] = {}

    def notify(self, conversation_id: UUID) -> None:
        """Enqueue a conversation for processing. Safe to call from any coroutine."""
        self._pending_conversations.add(conversation_id)
        self._trigger.set()

    async def start(self) -> None:
        """Start the worker: run catch-up sweep, then launch background loop."""
        if self._running:
            return
        self._running = True
        await self._startup_catchup()
        self._task = asyncio.create_task(self._run_loop(), name="diagnosis-worker")
        logger.info("DiagnosisWorker started")

    async def stop(self) -> None:
        """Stop the worker gracefully. Processes any remaining pending conversations."""
        if not self._running:
            return
        self._running = False
        self._trigger.set()  # wake up the loop so it can exit
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=30)
            except asyncio.TimeoutError:
                logger.warning("DiagnosisWorker shutdown timed out after 30s")
                self._task.cancel()
            self._task = None
        logger.info("DiagnosisWorker stopped")

    async def _startup_catchup(self) -> None:
        """On startup, enqueue conversations with undiagnosed traces."""
        try:
            async with get_db_session() as db:
                result = await db.execute(
                    text("""
                        SELECT conversation_id
                        FROM (
                            SELECT conversation_id, MIN(created_at) AS earliest
                            FROM task_traces
                            WHERE diagnosed = FALSE
                              AND conversation_id IS NOT NULL
                            GROUP BY conversation_id
                            ORDER BY earliest ASC
                            LIMIT :limit
                        ) sub
                    """),
                    {"limit": STARTUP_CATCHUP_LIMIT},
                )
                rows = result.fetchall()
                for row in rows:
                    self._pending_conversations.add(row[0])
                if rows:
                    self._trigger.set()
                    logger.info(f"DiagnosisWorker catch-up: enqueued {len(rows)} conversations")
        except Exception as e:
            logger.error(f"DiagnosisWorker catch-up failed: {e}")

    async def _run_loop(self) -> None:
        """Main loop: wait for trigger, debounce, drain pending set."""
        while self._running:
            try:
                await self._trigger.wait()
                self._trigger.clear()

                if not self._running:
                    break

                # Debounce: let additional notifications arrive
                await asyncio.sleep(DEBOUNCE_SECONDS)

                # Drain pending set
                batch = self._pending_conversations.copy()
                self._pending_conversations.clear()

                for conv_id in batch:
                    if not self._running:
                        # Re-add unprocessed to pending for next startup
                        self._pending_conversations.update(batch - {conv_id})
                        break
                    if conv_id in self._in_flight:
                        # Re-add for next iteration
                        self._pending_conversations.add(conv_id)
                        continue
                    await self._process_conversation(conv_id)

            except asyncio.CancelledError:
                logger.info("DiagnosisWorker loop cancelled")
                break
            except Exception as e:
                logger.error(f"DiagnosisWorker loop error: {e}")
                await asyncio.sleep(1)  # Prevent tight error loops

    async def _process_conversation(self, conversation_id: UUID) -> None:
        """Run the full learning pipeline for one conversation."""
        self._in_flight.add(conversation_id)
        try:
            async with get_db_session() as db:
                # Step 6: Get traces
                traces = await get_traces_for_conversation(conversation_id, db)
                if not traces:
                    logger.debug(f"No traces for conversation {conversation_id}")
                    return

                # Step 7: Filter undiagnosed
                undiagnosed = [t for t in traces if not t.diagnosed]
                if not undiagnosed:
                    logger.debug(f"All traces already diagnosed for {conversation_id}")
                    return

                # Step 8: Get conversation bookends
                user_query, final_response = await get_conversation_bookends(
                    conversation_id, db
                )

                # Step 9: Truncate for diagnosis
                truncated = truncate_traces_for_diagnosis(undiagnosed)

                # Step 10: Classify outcome
                outcome = await classify_conversation_outcome(
                    truncated, final_response, user_query
                )
                increment("outcomes_classified")
                logger.info(
                    f"Conversation {conversation_id}: outcome={outcome.value}, "
                    f"traces={len(undiagnosed)}"
                )

                # Step 11: Resolve consulted procedures
                consulted = await get_consulted_procedures_for_traces(undiagnosed, db)

                # Step 12: Update procedural feedback
                await update_procedural_feedback(
                    conversation_id, outcome, consulted, db
                )

                # Step 13: Derive workflow user_id
                workflow_user_id = "system"
                for t in undiagnosed:
                    if t.user_id and t.user_id != "system":
                        workflow_user_id = t.user_id
                        break

                # Step 14: Handle failure/partial outcomes
                if outcome in (ConversationOutcome.FAILURE, ConversationOutcome.PARTIAL):
                    # 14a: Diagnose failure
                    diagnosis = await diagnose_failure(
                        conversation_id, truncated, user_query, final_response, db
                    )
                    increment("diagnoses_run")

                    # 14b: Route through adaptation (006 gates handle filtering)
                    result = await adaptation_router(diagnosis, db)
                    increment("adaptations_run")

                    # 14c: Check for adaptation error → treat as transient
                    if result.action == "error":
                        raise RuntimeError(
                            f"Adaptation error for {conversation_id}: {result.error}"
                        )

                # Step 15: Handle success outcome
                elif outcome == ConversationOutcome.SUCCESS:
                    await maybe_create_procedural_memory(
                        undiagnosed, outcome, user_query, consulted, db,
                        user_id=workflow_user_id,
                    )

                # Step 16: Mark traces as diagnosed
                for t in undiagnosed:
                    t.diagnosed = True

                # Step 17: Commit (only on terminal success path)
                await db.commit()

                # Step 18: Clear retry count on success
                self._retry_counts.pop(conversation_id, None)

                # Step 19: Monitoring
                increment("conversations_processed")
                increment("traces_diagnosed", len(undiagnosed))

        except Exception as e:
            # Rollback is handled by get_db_session context manager
            logger.error(
                f"DiagnosisWorker error processing {conversation_id}: {e}\n"
                f"{traceback.format_exc()}"
            )

            # Increment retry count
            count = self._retry_counts.get(conversation_id, 0) + 1
            self._retry_counts[conversation_id] = count

            # Poison-message handling
            if count >= MAX_RETRIES:
                await self._handle_poison(conversation_id, count, str(e))
        finally:
            self._in_flight.discard(conversation_id)

    async def _handle_poison(
        self, conversation_id: UUID, retry_count: int, last_error: str
    ) -> None:
        """Mark poisoned conversation traces as diagnosed to prevent infinite retry."""
        try:
            async with get_db_session() as db:
                # Persist cooldown metadata on undiagnosed traces
                cooldown_meta = {
                    "poisoned": True,
                    "retry_count": retry_count,
                    "last_error": last_error[:500],
                    "cooled_at": datetime.utcnow().isoformat(),
                }
                await db.execute(
                    text("""
                        UPDATE task_traces
                        SET diagnosed = TRUE,
                            metadata = COALESCE(metadata, '{}'::jsonb) || :meta::jsonb
                        WHERE conversation_id = :conv_id
                          AND diagnosed = FALSE
                    """),
                    {
                        "conv_id": conversation_id,
                        "meta": json.dumps(cooldown_meta),
                    },
                )

                # Log terminal audit action
                await log_learning_decision(
                    db=db,
                    diagnosis_id=None,
                    action=AuditAction.ERROR,
                    gate_that_stopped=None,
                    reason=f"Poison conversation after {retry_count} retries: {last_error[:200]}",
                    conversation_id=conversation_id,
                )

                await db.commit()
                self._retry_counts.pop(conversation_id, None)
                increment("poison_conversations")
                logger.warning(
                    f"Marked conversation {conversation_id} as poisoned after "
                    f"{retry_count} retries"
                )
        except Exception as e:
            logger.error(f"Failed to handle poison for {conversation_id}: {e}")


# Module-level singleton
diagnosis_worker = DiagnosisWorker()
