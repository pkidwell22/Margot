"""Background worker that polls scheduled_reminders and dispatches due reminders.

Supports two modes:
  - Co-located: started as an asyncio task inside the FastAPI lifespan (dev/single-process)
  - Dedicated:  run as standalone process via `python -m app.workers.reminder_worker`
"""

import asyncio
import logging
import os
import random
import socket
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.database import get_db_session

logger = logging.getLogger(__name__)


class ReminderWorker:
    """Polls scheduled_reminders for due items, claims them with row-level locks,
    dispatches (Phase 1: log only), and handles retries with exponential backoff."""

    POLL_INTERVAL_BUSY = 1.0    # seconds between polls when work was found
    POLL_INTERVAL_IDLE = 5.0    # seconds between polls when no work
    BACKOFF_SCHEDULE = [2, 10, 30, 120, 600]  # seconds per attempt

    MAINTENANCE_INTERVAL = 86400  # 24 hours
    HEALTH_CHECK_INTERVAL = 300   # 5 minutes
    EVENT_RETENTION_DAYS = 30

    def __init__(self):
        from app.config import settings
        self._running = False
        self._task: asyncio.Task | None = None
        self._last_maintenance: float = 0.0
        self._last_health_check: float = 0.0
        self._batch_size = settings.worker_batch_size
        self._lease_duration = settings.worker_lease_seconds
        self._worker_id = (
            f"worker-{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
        )
        logger.info(f"[WORKER] Initialized worker_id={self._worker_id}")

    async def start(self):
        """Start the poll loop as a background asyncio task."""
        self._running = True
        self._task = asyncio.create_task(self._poll_loop())
        logger.info(f"[WORKER] Poll loop started (worker_id={self._worker_id})")

    async def stop(self):
        """Gracefully stop the poll loop."""
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info(f"[WORKER] Poll loop stopped (worker_id={self._worker_id})")

    async def recover_expired_leases(self):
        """Reset reminders stuck in 'processing' with expired leases back to retry_wait."""
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    UPDATE scheduled_reminders
                    SET status = 'retry_wait',
                        next_attempt_at = NOW(),
                        lock_owner = NULL,
                        lock_expires_at = NULL,
                        updated_at = NOW()
                    WHERE status = 'processing'
                      AND lock_expires_at < NOW()
                """)
            )
            if result.rowcount > 0:
                logger.warning(
                    f"[WORKER] Recovered {result.rowcount} expired leases"
                )

    # ── Internal ──

    async def _poll_loop(self):
        """Main loop: claim batch, process each, sleep, run maintenance and health checks."""
        while self._running:
            try:
                await self._maybe_run_maintenance()
                await self._maybe_check_health()

                claimed = await self._claim_batch()
                if claimed:
                    for reminder in claimed:
                        await self._process_reminder(reminder)
                    await asyncio.sleep(self.POLL_INTERVAL_BUSY)
                else:
                    await asyncio.sleep(self.POLL_INTERVAL_IDLE)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("[WORKER] Unexpected error in poll loop")
                await asyncio.sleep(self.POLL_INTERVAL_IDLE)

    async def _maybe_run_maintenance(self):
        """Run daily cleanup of old notification events and delivery attempts."""
        import time

        now = time.time()
        if (now - self._last_maintenance) < self.MAINTENANCE_INTERVAL:
            return

        self._last_maintenance = now
        try:
            async with get_db_session() as db:
                # Delete old delivery attempts first (FK reference)
                result = await db.execute(
                    text("""
                        DELETE FROM notification_delivery_attempts
                        WHERE event_id IN (
                            SELECT id FROM notification_events
                            WHERE created_at < NOW() - make_interval(days => :days)
                        )
                    """),
                    {"days": self.EVENT_RETENTION_DAYS},
                )
                attempts_deleted = result.rowcount or 0

                # Delete old events
                result = await db.execute(
                    text("""
                        DELETE FROM notification_events
                        WHERE created_at < NOW() - make_interval(days => :days)
                    """),
                    {"days": self.EVENT_RETENTION_DAYS},
                )
                events_deleted = result.rowcount or 0

            if attempts_deleted or events_deleted:
                logger.info(
                    f"[WORKER] Maintenance: deleted {events_deleted} events, "
                    f"{attempts_deleted} attempts older than {self.EVENT_RETENTION_DAYS} days"
                )
        except Exception:
            logger.exception("[WORKER] Maintenance task failed")

    async def _maybe_check_health(self):
        """Run health alerts every HEALTH_CHECK_INTERVAL seconds."""
        import time

        now = time.time()
        if (now - self._last_health_check) < self.HEALTH_CHECK_INTERVAL:
            return

        self._last_health_check = now
        try:
            await self._check_health_alerts()
        except Exception:
            logger.exception("[WORKER] Health check failed")

    async def _check_health_alerts(self):
        """Check system health metrics and log warnings when thresholds breached."""
        async with get_db_session() as db:
            # Due lag
            result = await db.execute(text("""
                SELECT MAX(EXTRACT(EPOCH FROM NOW() - due_at))
                FROM scheduled_reminders
                WHERE status IN ('scheduled', 'retry_wait')
                  AND COALESCE(next_attempt_at, due_at) <= NOW()
            """))
            row = result.fetchone()
            due_lag = round(row[0], 1) if row and row[0] else 0
            if due_lag > 30:
                logger.warning(
                    f"[HEALTH] due_lag={due_lag}s exceeds 30s threshold — "
                    "check worker health, restart if needed"
                )

            # Dead letter count
            result = await db.execute(text(
                "SELECT COUNT(*) FROM scheduled_reminders WHERE status = 'dead_letter'"
            ))
            dead_count = result.scalar() or 0
            if dead_count > 5:
                logger.warning(
                    f"[HEALTH] dead_letter_count={dead_count} exceeds 5 — "
                    "triage via /notifications/dead-letter endpoint"
                )

            # Retry backlog
            result = await db.execute(text(
                "SELECT COUNT(*) FROM scheduled_reminders WHERE status = 'retry_wait'"
            ))
            retry_count = result.scalar() or 0
            if retry_count > 50:
                logger.warning(
                    f"[HEALTH] retry_backlog={retry_count} exceeds 50 — "
                    "check APNs connectivity, review error logs"
                )

    async def _claim_batch(self) -> list[dict]:
        """Atomically claim a batch of due reminders using FOR UPDATE SKIP LOCKED."""
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    WITH claimable AS (
                        SELECT id
                        FROM scheduled_reminders
                        WHERE status IN ('scheduled', 'retry_wait')
                          AND COALESCE(next_attempt_at, due_at) <= NOW()
                          AND (lock_expires_at IS NULL OR lock_expires_at < NOW())
                        ORDER BY due_at ASC
                        LIMIT :batch_size
                        FOR UPDATE SKIP LOCKED
                    )
                    UPDATE scheduled_reminders sr
                    SET status = 'processing',
                        lock_owner = :worker_id,
                        lock_expires_at = NOW() + make_interval(secs => :lease_duration),
                        updated_at = NOW()
                    FROM claimable
                    WHERE sr.id = claimable.id
                    RETURNING sr.*
                """),
                {
                    "batch_size": self._batch_size,
                    "worker_id": self._worker_id,
                    "lease_duration": self._lease_duration,
                },
            )
            rows = result.mappings().all()
            if rows:
                logger.info(f"[WORKER] Claimed {len(rows)} reminders")
            return [dict(r) for r in rows]

    async def _process_reminder(self, reminder: dict):
        """Dispatch a single reminder via the notification orchestrator (or stub)."""
        reminder_id = reminder["id"]
        try:
            from app.config import settings as _settings

            if _settings.notification_orchestrator_enabled:
                from app.services.notification_orchestrator import NotificationOrchestrator

                orchestrator = NotificationOrchestrator.get_instance()
                result = await orchestrator.dispatch(
                    user_id=reminder["user_id"],
                    title=reminder["title"],
                    body=reminder["body"],
                    event_type="reminder",
                    priority=reminder.get("priority", "normal"),
                    conversation_id=str(reminder["conversation_id"]) if reminder.get("conversation_id") else None,
                    reminder_id=str(reminder_id),
                    dedupe_key=f"reminder:{reminder_id}",
                )
                logger.info(
                    f"[WORKER] reminder_id={reminder_id} status=dispatched "
                    f"event_id={result.event_id} ws={result.ws_sent} apns={result.apns_sent}"
                )

                # Only mark dispatched if at least one channel accepted delivery.
                # If all channels failed with retryable errors, raise to trigger
                # _handle_failure retry logic.
                if not (result.ws_sent or result.apns_sent):
                    if result.has_retryable_failure:
                        raise RuntimeError(
                            f"No delivery channel accepted (retryable): "
                            f"event_id={result.event_id}"
                        )
                    # Non-retryable (no tokens, disabled, permanent) — mark
                    # dispatched anyway; retry won't help.
                    logger.warning(
                        f"[WORKER] No delivery route for reminder {reminder_id} "
                        f"(event_id={result.event_id}), marking dispatched"
                    )
            else:
                # Stub (orchestrator disabled): log-only, same as Phase 1
                logger.warning(
                    f"[WORKER] STUB DISPATCH (no delivery) reminder id={reminder_id} "
                    f"title={reminder['title']!r} user={reminder['user_id']}"
                )

            # Mark dispatched (NOT completed -- completed is terminal after ack/read)
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        UPDATE scheduled_reminders
                        SET status = 'dispatched',
                            lock_owner = NULL,
                            lock_expires_at = NULL,
                            updated_at = NOW()
                        WHERE id = :id
                    """),
                    {"id": reminder_id},
                )
            logger.info(f"[WORKER] Reminder {reminder_id} dispatched successfully")
            now = datetime.now(timezone.utc)
            due_at = reminder.get("due_at")
            if due_at:
                if due_at.tzinfo is None:
                    due_at = due_at.replace(tzinfo=timezone.utc)
                due_lag = round((now - due_at).total_seconds(), 1)
            else:
                due_lag = 0
            logger.info("[METRICS] reminder_dispatched", extra={
                "metric": "reminder_dispatched",
                "reminder_id": str(reminder_id),
                "due_lag_seconds": due_lag,
            })

        except Exception as exc:
            await self._handle_failure(reminder, exc)

    async def _handle_failure(self, reminder: dict, exc: Exception):
        """Handle a failed dispatch: retry with backoff or dead-letter."""
        reminder_id = reminder["id"]
        new_attempt_count = reminder["attempt_count"] + 1
        max_attempts = reminder["max_attempts"]  # per-row value
        error_msg = f"{type(exc).__name__}: {exc}"

        logger.error(
            f"[WORKER] Reminder {reminder_id} failed (attempt {new_attempt_count}/{max_attempts}): {error_msg}"
        )
        logger.warning("[METRICS] reminder_failure", extra={
            "metric": "reminder_failure",
            "reminder_id": str(reminder_id),
            "attempt": new_attempt_count,
            "terminal": new_attempt_count >= max_attempts,
        })

        async with get_db_session() as db:
            if new_attempt_count >= max_attempts:
                # Dead-letter
                await db.execute(
                    text("""
                        UPDATE scheduled_reminders
                        SET status = 'dead_letter',
                            attempt_count = :attempt_count,
                            last_error = :last_error,
                            lock_owner = NULL,
                            lock_expires_at = NULL,
                            updated_at = NOW()
                        WHERE id = :id
                    """),
                    {
                        "id": reminder_id,
                        "attempt_count": new_attempt_count,
                        "last_error": error_msg,
                    },
                )
                logger.warning(
                    f"[WORKER] reminder_id={reminder_id} status=dead_letter "
                    f"attempts={new_attempt_count}/{max_attempts}"
                )
            else:
                # Retry with backoff
                next_retry = self._next_retry_time(new_attempt_count)
                await db.execute(
                    text("""
                        UPDATE scheduled_reminders
                        SET status = 'retry_wait',
                            attempt_count = :attempt_count,
                            next_attempt_at = :next_attempt_at,
                            last_error = :last_error,
                            lock_owner = NULL,
                            lock_expires_at = NULL,
                            updated_at = NOW()
                        WHERE id = :id
                    """),
                    {
                        "id": reminder_id,
                        "attempt_count": new_attempt_count,
                        "next_attempt_at": next_retry,
                        "last_error": error_msg,
                    },
                )
                logger.info(
                    f"[WORKER] Reminder {reminder_id} scheduled for retry at {next_retry}"
                )

    def _next_retry_time(self, attempt_count: int) -> datetime:
        """Compute next retry time with jittered exponential backoff.

        attempt_count is 1-based (already incremented before calling this).
        """
        index = min(attempt_count - 1, len(self.BACKOFF_SCHEDULE) - 1)
        delay = self.BACKOFF_SCHEDULE[index]
        jitter = random.uniform(0, delay * 0.2)
        return datetime.now(timezone.utc) + timedelta(seconds=delay + jitter)


async def main():
    """Standalone entry point for dedicated-process mode."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    from app.config import settings
    if settings.worker_mode not in ("colocated", "dedicated"):
        logger.error(
            f"[WORKER] worker_mode={settings.worker_mode!r} — "
            "set WORKER_MODE=colocated or WORKER_MODE=dedicated to run"
        )
        return
    worker = ReminderWorker()
    logger.info("[WORKER] Starting in dedicated-process mode")
    await worker.recover_expired_leases()
    worker._running = True
    try:
        await worker._poll_loop()
    except KeyboardInterrupt:
        logger.info("[WORKER] Shutting down (keyboard interrupt)")
    finally:
        worker._running = False


if __name__ == "__main__":
    asyncio.run(main())
