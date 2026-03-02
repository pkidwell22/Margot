"""
LOBSTER3-007: Daily learning digest — stats gathering, formatting, and email delivery.

Cadence: daily at midnight local time.
Delivery: Gmail API via stored OAuth credentials (Mountain Meadow productivity connection).
Fallback: logs the digest body if email delivery fails.
"""

import asyncio
import base64
import logging
import os
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from typing import Optional

from sqlalchemy import text

from app.database import get_db_session
from app.services.learning.maintenance import run_all_cleanup
from app.services.learning.monitoring import get_today

logger = logging.getLogger(__name__)

DIGEST_RECIPIENT_EMAIL = os.getenv("DIGEST_RECIPIENT_EMAIL", "")
DIGEST_GMAIL_CONNECTION_NAME = os.getenv(
    "DIGEST_GMAIL_CONNECTION_NAME", "Mountain Meadow Gmail"
)
DIGEST_USER_ID = os.getenv("DIGEST_USER_ID", "system")
if DIGEST_USER_ID == "system":
    logger.warning("DIGEST_USER_ID not set, using system default")


# ---------------------------------------------------------------------------
# Stats gathering
# ---------------------------------------------------------------------------

async def gather_digest_stats(since: datetime, db) -> dict:
    """Gather learning loop statistics since a given timestamp."""
    stats: dict = {}

    # Total / failure / success traces
    result = await db.execute(
        text("""
            SELECT
                COUNT(*) AS total,
                COUNT(*) FILTER (WHERE outcome = 'error') AS failures,
                COUNT(*) FILTER (WHERE outcome = 'success') AS successes
            FROM task_traces
            WHERE created_at >= :since
        """),
        {"since": since},
    )
    row = result.fetchone()
    stats["total_traces"] = row.total if row else 0
    stats["failure_traces"] = row.failures if row else 0
    stats["success_traces"] = row.successes if row else 0

    # Top error category
    result = await db.execute(
        text("""
            SELECT root_cause_category, COUNT(*) AS cnt
            FROM failure_diagnoses
            WHERE created_at >= :since
            GROUP BY root_cause_category
            ORDER BY cnt DESC
            LIMIT 1
        """),
        {"since": since},
    )
    row = result.fetchone()
    stats["top_error_category"] = row.root_cause_category if row else None

    # Diagnoses run
    result = await db.execute(
        text("""
            SELECT COUNT(*) AS cnt FROM failure_diagnoses
            WHERE created_at >= :since
        """),
        {"since": since},
    )
    stats["diagnoses_run"] = result.scalar() or 0

    # New workflows (created_procedure actions)
    result = await db.execute(
        text("""
            SELECT metadata->>'procedure_name' AS name,
                   reason AS description
            FROM learning_audit_log
            WHERE action = 'created_procedure'
              AND created_at >= :since
            ORDER BY created_at DESC
        """),
        {"since": since},
    )
    stats["new_workflows"] = [
        {"name": r.name or "unnamed", "description": r.description or ""}
        for r in result.fetchall()
    ]

    # Updated workflows
    result = await db.execute(
        text("""
            SELECT metadata->>'procedure_name' AS name,
                   reason AS description
            FROM learning_audit_log
            WHERE action = 'updated_procedure'
              AND created_at >= :since
            ORDER BY created_at DESC
        """),
        {"since": since},
    )
    stats["updated_workflows"] = [
        {"name": r.name or "unnamed", "description": r.description or ""}
        for r in result.fetchall()
    ]

    # New skills
    result = await db.execute(
        text("""
            SELECT metadata->>'skill_name' AS name,
                   reason AS description
            FROM learning_audit_log
            WHERE action = 'created_skill'
              AND created_at >= :since
            ORDER BY created_at DESC
        """),
        {"since": since},
    )
    stats["new_skills"] = [
        {"name": r.name or "unnamed", "description": r.description or ""}
        for r in result.fetchall()
    ]

    # Gates blocked
    result = await db.execute(
        text("""
            SELECT gate_that_stopped, COUNT(*) AS cnt
            FROM learning_audit_log
            WHERE gate_that_stopped IS NOT NULL
              AND created_at >= :since
            GROUP BY gate_that_stopped
            ORDER BY cnt DESC
        """),
        {"since": since},
    )
    stats["gates_blocked"] = {r.gate_that_stopped: r.cnt for r in result.fetchall()}

    # Recurring patterns (3+ similar failures)
    result = await db.execute(
        text("""
            SELECT root_cause_category, failing_tool, COUNT(*) AS cnt
            FROM failure_diagnoses
            WHERE created_at >= :since
            GROUP BY root_cause_category, failing_tool
            HAVING COUNT(*) >= 3
            ORDER BY cnt DESC
            LIMIT 5
        """),
        {"since": since},
    )
    stats["recurring_patterns"] = [
        {
            "error_category": r.root_cause_category,
            "tool": r.failing_tool,
            "count": r.cnt,
        }
        for r in result.fetchall()
    ]

    # Total adaptations
    result = await db.execute(
        text("""
            SELECT COUNT(*) AS cnt FROM learning_audit_log
            WHERE action IN ('created_procedure', 'updated_procedure', 'created_skill')
              AND created_at >= :since
        """),
        {"since": since},
    )
    stats["total_adaptations"] = result.scalar() or 0

    return stats


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def format_digest_email(stats: dict, date_str: str) -> str:
    """Format stats into a readable HTML email body."""
    lines = [
        f"<h2>Margot Learning Digest — {date_str}</h2>",
        "<h3>Trace Summary</h3>",
        "<ul>",
        f"  <li>Total traces: <b>{stats['total_traces']}</b></li>",
        f"  <li>Success: <b>{stats['success_traces']}</b></li>",
        f"  <li>Failures: <b>{stats['failure_traces']}</b></li>",
        "</ul>",
    ]

    if stats.get("top_error_category"):
        lines.append(f"<p>Top error category: <b>{stats['top_error_category']}</b></p>")

    lines.append(f"<p>Diagnoses run: <b>{stats['diagnoses_run']}</b></p>")
    lines.append(f"<p>Total adaptations: <b>{stats['total_adaptations']}</b></p>")

    if stats.get("new_workflows"):
        lines.append("<h3>New Workflows</h3><ul>")
        for w in stats["new_workflows"]:
            lines.append(f"  <li><b>{w['name']}</b>: {w['description']}</li>")
        lines.append("</ul>")

    if stats.get("updated_workflows"):
        lines.append("<h3>Updated Workflows</h3><ul>")
        for w in stats["updated_workflows"]:
            lines.append(f"  <li><b>{w['name']}</b>: {w['description']}</li>")
        lines.append("</ul>")

    if stats.get("new_skills"):
        lines.append("<h3>New Skills</h3><ul>")
        for s in stats["new_skills"]:
            lines.append(f"  <li><b>{s['name']}</b>: {s['description']}</li>")
        lines.append("</ul>")

    if stats.get("gates_blocked"):
        lines.append("<h3>Gates That Blocked</h3><ul>")
        for gate, count in stats["gates_blocked"].items():
            lines.append(f"  <li>{gate}: <b>{count}</b></li>")
        lines.append("</ul>")

    if stats.get("recurring_patterns"):
        lines.append("<h3>Recurring Failure Patterns</h3><ul>")
        for p in stats["recurring_patterns"]:
            lines.append(
                f"  <li>{p['error_category']} / {p['tool']}: "
                f"<b>{p['count']} occurrences</b></li>"
            )
        lines.append("</ul>")

    # In-memory counters
    counters = get_today()
    if counters:
        lines.append("<h3>Worker Counters (in-memory)</h3><ul>")
        for k, v in sorted(counters.items()):
            lines.append(f"  <li>{k}: <b>{v}</b></li>")
        lines.append("</ul>")

    lines.append(
        "<hr><p style='color:#888;font-size:12px'>"
        "Generated by Margot Learning Loop (LOBSTER3-007)</p>"
    )

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Email delivery via stored OAuth
# ---------------------------------------------------------------------------

async def send_digest_email(subject: str, html_body: str) -> bool:
    """Send digest email via Gmail API using stored OAuth credentials.

    Returns True on success, False on failure (with logged fallback).
    """
    try:
        from app.services.google_cloud.connection_manager import get_connection_manager

        cm = get_connection_manager()
        async with get_db_session() as db:
            # Find the productivity connection by name
            connections = await cm.list_connections(db, DIGEST_USER_ID)
            target = None
            for conn in connections:
                if conn["name"] == DIGEST_GMAIL_CONNECTION_NAME:
                    target = conn
                    break

            if not target:
                logger.warning(
                    f"No connection named '{DIGEST_GMAIL_CONNECTION_NAME}' found. "
                    "Digest will be logged only."
                )
                return False

            # Get decrypted credentials
            creds_data = await cm.get_credentials(
                db, target["id"], DIGEST_USER_ID
            )
            if not creds_data:
                logger.warning("Could not get credentials for digest email")
                return False

        # Build Gmail API client
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials(
            token=creds_data.get("access_token"),
            refresh_token=creds_data["refresh_token"],
            token_uri="https://oauth2.googleapis.com/token",
            client_id=creds_data["client_id"],
            client_secret=creds_data["client_secret"],
        )

        service = build("gmail", "v1", credentials=creds)

        recipient = DIGEST_RECIPIENT_EMAIL or creds_data.get("google_email", "")
        if not recipient:
            logger.warning("No digest recipient email configured")
            return False

        message = MIMEText(html_body, "html")
        message["to"] = recipient
        message["from"] = creds_data.get("google_email", "")
        message["subject"] = subject

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        service.users().messages().send(
            userId="me", body={"raw": raw}
        ).execute()

        logger.info(f"Digest email sent to {recipient}")
        return True

    except Exception as e:
        logger.error(f"Failed to send digest email: {e}")
        return False


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------

class DigestScheduler:
    """Runs the daily digest at midnight local time."""

    def __init__(self):
        self._running: bool = False
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(
            self._schedule_loop(), name="digest-scheduler"
        )
        logger.info("DigestScheduler started")

    async def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("DigestScheduler stopped")

    async def _schedule_loop(self) -> None:
        """Sleep until next midnight, then send digest + run cleanup."""
        while self._running:
            try:
                now = datetime.now()
                tomorrow = (now + timedelta(days=1)).replace(
                    hour=0, minute=0, second=0, microsecond=0
                )
                wait_seconds = (tomorrow - now).total_seconds()
                logger.info(
                    f"DigestScheduler: next digest in {wait_seconds:.0f}s "
                    f"(at {tomorrow.isoformat()})"
                )
                await asyncio.sleep(wait_seconds)

                if not self._running:
                    break

                await self._send_digest()

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"DigestScheduler error: {e}")
                await asyncio.sleep(60)

    async def _send_digest(self) -> None:
        """Gather stats, format, send email, then run cleanup."""
        since = datetime.utcnow() - timedelta(hours=24)
        date_str = datetime.now().strftime("%Y-%m-%d")

        try:
            async with get_db_session() as db:
                stats = await gather_digest_stats(since, db)

            # Skip if nothing happened
            if stats["total_traces"] == 0 and stats.get("total_adaptations", 0) == 0:
                logger.info("DigestScheduler: no activity, skipping digest")
                # Still run cleanup
                cleanup_results = await run_all_cleanup()
                logger.info(f"Post-digest cleanup: {cleanup_results}")
                return

            subject = f"Margot Learning Digest — {date_str}"
            body = format_digest_email(stats, date_str)

            sent = await send_digest_email(subject, body)
            if not sent:
                # Fallback: log the digest
                logger.info(f"DIGEST FALLBACK:\n{body}")

        except Exception as e:
            logger.error(f"Digest generation failed: {e}")

        # Run cleanup after digest regardless
        try:
            cleanup_results = await run_all_cleanup()
            logger.info(f"Post-digest cleanup: {cleanup_results}")
        except Exception as e:
            logger.error(f"Post-digest cleanup failed: {e}")


# Module-level singleton
digest_scheduler = DigestScheduler()
