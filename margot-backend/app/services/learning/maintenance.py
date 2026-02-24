"""
LOBSTER3-007: Retention cleanup for learning loop tables.

Retention policy:
  - Success traces (diagnosed):     48h  (configurable via TRACE_SUCCESS_RETENTION_HOURS)
  - Success traces (undiagnosed):   30 days (safety net)
  - Error/partial traces (diagnosed): 90 days
  - Error/partial traces (undiagnosed): NEVER deleted
  - Non-coordinator traces:         14 days
  - Failure diagnoses (processed):  180 days
  - Failure diagnoses (unprocessed): NEVER deleted
  - Audit log:                      365 days
"""

import logging
import os
from datetime import datetime, timedelta

from sqlalchemy import text

from app.database import get_db_session

logger = logging.getLogger(__name__)

TRACE_SUCCESS_RETENTION_HOURS = int(os.getenv("TRACE_SUCCESS_RETENTION_HOURS", "48"))
FAILURE_DIAGNOSIS_RETENTION_DAYS = 180
AUDIT_LOG_RETENTION_DAYS = 365


async def cleanup_old_traces(db) -> int:
    """Delete traces past their retention window. Returns total rows deleted."""
    now = datetime.utcnow()
    total_deleted = 0

    # 1. Diagnosed success traces older than retention window
    cutoff_success = now - timedelta(hours=TRACE_SUCCESS_RETENTION_HOURS)
    result = await db.execute(
        text("""
            DELETE FROM task_traces
            WHERE outcome = 'success'
              AND diagnosed = TRUE
              AND created_at < :cutoff
        """),
        {"cutoff": cutoff_success},
    )
    count = result.rowcount
    total_deleted += count
    logger.info(f"[CLEANUP] Deleted {count} diagnosed success traces (>{TRACE_SUCCESS_RETENTION_HOURS}h)")

    # 2. Undiagnosed success traces older than 30 days (safety net)
    cutoff_safety = now - timedelta(days=30)
    result = await db.execute(
        text("""
            DELETE FROM task_traces
            WHERE outcome = 'success'
              AND diagnosed = FALSE
              AND created_at < :cutoff
        """),
        {"cutoff": cutoff_safety},
    )
    count = result.rowcount
    total_deleted += count
    if count:
        logger.warning(f"[CLEANUP] Deleted {count} undiagnosed success traces (>30d safety net)")

    # 3. Diagnosed error/partial/empty traces older than 90 days
    cutoff_errors = now - timedelta(days=90)
    result = await db.execute(
        text("""
            DELETE FROM task_traces
            WHERE outcome IN ('error', 'empty', 'partial')
              AND diagnosed = TRUE
              AND created_at < :cutoff
        """),
        {"cutoff": cutoff_errors},
    )
    count = result.rowcount
    total_deleted += count
    logger.info(f"[CLEANUP] Deleted {count} diagnosed error/partial traces (>90d)")

    # 4. Non-coordinator traces older than 14 days
    cutoff_non_coord = now - timedelta(days=14)
    result = await db.execute(
        text("""
            DELETE FROM task_traces
            WHERE source != 'coordinator'
              AND created_at < :cutoff
        """),
        {"cutoff": cutoff_non_coord},
    )
    count = result.rowcount
    total_deleted += count
    logger.info(f"[CLEANUP] Deleted {count} non-coordinator traces (>14d)")

    # NOTE: Undiagnosed error/partial traces are NEVER deleted (pipeline gap indicator)

    return total_deleted


async def cleanup_old_diagnoses(db) -> int:
    """Delete processed failure diagnoses past retention. Returns rows deleted."""
    cutoff = datetime.utcnow() - timedelta(days=FAILURE_DIAGNOSIS_RETENTION_DAYS)
    result = await db.execute(
        text("""
            DELETE FROM failure_diagnoses
            WHERE processed = TRUE
              AND created_at < :cutoff
        """),
        {"cutoff": cutoff},
    )
    count = result.rowcount
    logger.info(f"[CLEANUP] Deleted {count} processed diagnoses (>{FAILURE_DIAGNOSIS_RETENTION_DAYS}d)")
    # NOTE: Unprocessed diagnoses are NEVER deleted (stuck pipeline indicator)
    return count


async def cleanup_old_audit_logs(db) -> int:
    """Delete audit log entries past retention. Returns rows deleted."""
    cutoff = datetime.utcnow() - timedelta(days=AUDIT_LOG_RETENTION_DAYS)
    result = await db.execute(
        text("""
            DELETE FROM learning_audit_log
            WHERE created_at < :cutoff
        """),
        {"cutoff": cutoff},
    )
    count = result.rowcount
    logger.info(f"[CLEANUP] Deleted {count} audit log entries (>{AUDIT_LOG_RETENTION_DAYS}d)")
    return count


async def run_all_cleanup() -> dict[str, int]:
    """Run all cleanup jobs. Returns counts per category."""
    results = {}
    async with get_db_session() as db:
        results["traces"] = await cleanup_old_traces(db)
        results["diagnoses"] = await cleanup_old_diagnoses(db)
        results["audit_logs"] = await cleanup_old_audit_logs(db)
    logger.info(f"[CLEANUP] All cleanup complete: {results}")
    return results
