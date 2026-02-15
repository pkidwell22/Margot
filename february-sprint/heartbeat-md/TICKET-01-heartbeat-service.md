# TICKET-HB-01: Heartbeat Service — Proactive Background Check-Ins

**Priority**: High (enables proactive AI behavior)
**Effort**: 60 minutes
**Risk**: Medium (new background service, touches coordinator flow)
**Status**: Ready for Implementation (Hardened Plan v2)
**Depends on**: IOS-PUSH TICKET-01 (NotificationService), IOS-PUSH TICKET-03 (`send_notification` tool)

---

## Overview

Give Margot the ability to wake up on her own at scheduled times throughout the day, check a standing list of instructions (`HEARTBEAT.md`), use an approved heartbeat tool subset to investigate, and proactively notify Patrick via `send_notification` when something needs attention. If nothing needs attention, she logs `HEARTBEAT_OK` and goes back to sleep.

Inspired by Clawdbot's heartbeat pattern, adapted for Margot's architecture with fixed daily schedules instead of interval-based polling.

---

## Schedule & Rules

| Time | Purpose |
|------|---------|
| 9:00 AM | Morning briefing — email, calendar, overnight alerts |
| 12:00 PM | Midday check — follow-ups, traffic, anything urgent |
| 5:00 PM | End of day — wrap-up, reminders for tomorrow |
| 9:00 PM | Evening — final check before quiet hours |

**Quiet hours**: Midnight (00:00) to 9:00 AM — no heartbeats fire.

**Skip rules**:
- Skip if Patrick is in an active conversation (last **user** message within 10 minutes)
- Skip if backend just started (grace period of 2 minutes after boot to let MCP clients initialize)

**Missed slot policy (must-have)**:
- No backfill. If backend is down during a scheduled slot window, that slot is missed for the day.
- Do not execute catch-up heartbeats on restart.

**Reliability rules (must-have)**:
- Exactly once per slot/day in ET, even with multiple backend instances
- Heartbeat claiming must be DB-backed (in-memory state is optimization only)
- If execution fails before completion, slot claim should remain retryable only for transient failures
- Scheduler timezone source of truth is `America/New_York` (including DST transitions)

**Safety rules (must-have)**:
- Heartbeat execution timeout (hard cap) to avoid hung background tasks
- Notification rate limits to avoid accidental spam bursts
- Redact sensitive content before writing `response_summary` and `error_message`
- Heartbeat mode tool access must be restricted by explicit allowlist

---

## Database Schema

### New Table

```sql
-- Heartbeat execution log
CREATE TABLE IF NOT EXISTS heartbeat_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scheduled_date_et DATE NOT NULL,  -- ET calendar day of the scheduled slot
    scheduled_time VARCHAR(10) NOT NULL,  -- '09:00', '12:00', '17:00', '21:00'
    status VARCHAR(50) NOT NULL,  -- 'running', 'ok', 'notified', 'skipped_active', 'skipped_quiet', 'skipped_boot', 'timeout', 'error'
    claimed_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    started_at TIMESTAMP WITH TIME ZONE,
    executed_at TIMESTAMP WITH TIME ZONE,
    skip_reason VARCHAR(255),
    checklist_hash VARCHAR(64),  -- SHA256 of HEARTBEAT.md at execution time
    response_summary TEXT,  -- Redacted + truncated coordinator response (max 1000 chars)
    notifications_sent INTEGER DEFAULT 0,
    tool_calls_made INTEGER DEFAULT 0,
    attempt_count INTEGER DEFAULT 1,
    instance_id VARCHAR(100),
    correlation_id UUID DEFAULT gen_random_uuid(),
    duration_ms INTEGER,
    error_message TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    CONSTRAINT uq_heartbeat_slot UNIQUE (scheduled_date_et, scheduled_time)
);

CREATE INDEX IF NOT EXISTS idx_heartbeat_log_executed 
    ON heartbeat_log(executed_at DESC);
CREATE INDEX IF NOT EXISTS idx_heartbeat_log_status 
    ON heartbeat_log(status);
CREATE INDEX IF NOT EXISTS idx_heartbeat_log_date_time
    ON heartbeat_log(scheduled_date_et DESC, scheduled_time);
```

### Alembic Migration

**File**: `margot-backend/alembic/versions/012_add_heartbeat_log_table.py`

Follows the repo's existing Alembic pattern (see `005_add_uploaded_files_table.py` for reference).  
**Depends on**: Migration 011 (notification tables from IOS-PUSH TICKET-01).

```python
"""Add heartbeat_log table for proactive check-in tracking

Revision ID: 012_add_heartbeat_log
Revises: 011_add_notification_tables
Create Date: 2026-02-XX

Adds table for logging scheduled heartbeat executions:
- Enforces exactly-once slot claiming per ET day via unique constraint
- Tracks each heartbeat fire with status, duration, tool usage
- Supports skip tracking (quiet hours, active conversation, boot grace)
- Stores truncated coordinator response for debugging
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


# revision identifiers, used by Alembic.
revision: str = '012_add_heartbeat_log'
down_revision: Union[str, None] = '011_add_notification_tables'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Required for gen_random_uuid()
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.create_table(
        'heartbeat_log',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('scheduled_date_et', sa.Date(), nullable=False),
        sa.Column('scheduled_time', sa.String(10), nullable=False),  # '09:00', '12:00', '17:00', '21:00'
        sa.Column('status', sa.String(50), nullable=False),  # running, ok, notified, skipped_active, skipped_quiet, skipped_boot, timeout, error
        sa.Column('claimed_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('executed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('skip_reason', sa.String(255), nullable=True),
        sa.Column('checklist_hash', sa.String(64), nullable=True),  # SHA256 of HEARTBEAT.md
        sa.Column('response_summary', sa.Text(), nullable=True),  # Truncated coordinator response
        sa.Column('notifications_sent', sa.Integer(), server_default='0'),
        sa.Column('tool_calls_made', sa.Integer(), server_default='0'),
        sa.Column('attempt_count', sa.Integer(), server_default='1'),
        sa.Column('instance_id', sa.String(100), nullable=True),
        sa.Column('correlation_id', UUID(as_uuid=True), nullable=False, server_default=sa.text('gen_random_uuid()')),
        sa.Column('duration_ms', sa.Integer(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('scheduled_date_et', 'scheduled_time', name='uq_heartbeat_slot'),
    )

    op.create_index('idx_heartbeat_log_executed', 'heartbeat_log', ['executed_at'], postgresql_using='btree')
    op.create_index('idx_heartbeat_log_status', 'heartbeat_log', ['status'])
    op.create_index('idx_heartbeat_log_date_time', 'heartbeat_log', ['scheduled_date_et', 'scheduled_time'])


def downgrade() -> None:
    op.drop_index('idx_heartbeat_log_date_time', table_name='heartbeat_log')
    op.drop_index('idx_heartbeat_log_status', table_name='heartbeat_log')
    op.drop_index('idx_heartbeat_log_executed', table_name='heartbeat_log')
    op.drop_table('heartbeat_log')
```

### Exactly-Once Slot Claiming (Critical)

Before executing any heartbeat logic, claim the slot in DB:

```sql
INSERT INTO heartbeat_log (scheduled_date_et, scheduled_time, status, started_at, instance_id)
VALUES (:scheduled_date_et, :scheduled_time, 'running', NOW(), :instance_id)
ON CONFLICT (scheduled_date_et, scheduled_time) DO NOTHING
RETURNING id;
```

- If no row is returned, another instance already claimed/executed the slot -> skip execution
- If row is returned, this instance owns the slot and must finalize row status to one of:
  - `ok`, `notified`, `skipped_active`, `skipped_boot`, `timeout`, `error`
- Use `timeout` for coordinator hard-timeouts; reserve `error` for actual failures
- Retries (if implemented) should increment `attempt_count` on the same row (no duplicate rows)

Stuck-claim recovery:
- A slot in `running` state older than `HEARTBEAT_TIMEOUT_SECONDS + 120s` is stale and must be auto-finalized to `timeout`
- Add a sweeper step at scheduler start (or periodic) to recover stale `running` rows

---

## HEARTBEAT.md Checklist

**File**: `margot-backend/prompts/HEARTBEAT.md`

This file is read fresh from disk on every heartbeat execution. Patrick edits this to change what Margot checks — no code changes needed.

```markdown
# Heartbeat Checklist

You are running a scheduled background check-in. Review the items below and determine if anything needs Patrick's attention. Use only the heartbeat-approved tools available in this run.

## Email
- Check Gmail for unread messages from clients or anything that looks urgent
- Flag anything from Gate Depot or Light Exports contacts

## Calendar
- Check for upcoming meetings in the next 2 hours
- Flag any scheduling conflicts

## Website Monitoring
- If this is the morning (9 AM) or evening (9 PM) check, look at Gate Depot's Google Analytics for any significant traffic changes (>20% drop day-over-day)
- Check Google Search Console for any crawl errors or significant ranking changes

## General
- If you notice anything unusual or time-sensitive across any of your available tools, flag it

## Rules
- Only notify if something genuinely needs attention
- Be concise — notification titles should be 1-5 words, bodies 1-3 sentences
- Use appropriate priority levels (low/normal/high/critical)
- You can send multiple notifications if multiple things need attention
- If nothing needs attention, respond with exactly: HEARTBEAT_OK
```

---

## Heartbeat Service

**File**: `margot-backend/app/services/heartbeat_service.py`

```python
"""Heartbeat service for proactive background check-ins."""
import asyncio
import hashlib
import logging
import os
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from sqlalchemy import text

logger = logging.getLogger(__name__)

# Heartbeat target user (configurable)
HEARTBEAT_USER_ID = os.getenv("HEARTBEAT_USER_ID", "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e")

# Feature flag (recommended: default OFF outside production)
HEARTBEAT_ENABLED = os.getenv("HEARTBEAT_ENABLED", "false").lower() == "true"

# Scheduled heartbeat times (24-hour format, Eastern)
HEARTBEAT_SCHEDULE = ["09:00", "12:00", "17:00", "21:00"]

# Quiet hours: midnight to 9am
QUIET_START = 0   # midnight
QUIET_END = 9     # 9am

# Skip heartbeat if last chat message was within this window
ACTIVE_CONVERSATION_MINUTES = 10

# Grace period after backend boot before first heartbeat can fire
BOOT_GRACE_MINUTES = 2

# Tolerance window: heartbeat fires if within this many minutes of scheduled time
SCHEDULE_TOLERANCE_MINUTES = 5

# Hard timeout for coordinator run
HEARTBEAT_TIMEOUT_SECONDS = 90

# Safety cap for notifications in a single heartbeat
MAX_NOTIFICATIONS_PER_HEARTBEAT = 5

# Explicit heartbeat tool allowlist (do not grant unconstrained full tool access)
HEARTBEAT_ALLOWED_TOOLS = {
    "search_web",
    "gmail_search_messages",
    "gcal_list_events",
    "gcloud_run_report",
    "gcloud_query_gsc_analytics",
    "github_list_pull_requests",
    "github_list_workflow_runs",
    "send_notification",
}


class HeartbeatService:
    """Manages scheduled proactive check-ins using the coordinator."""

    def __init__(
        self,
        heartbeat_file: str = "prompts/HEARTBEAT.md",
    ):
        self.heartbeat_file = Path(heartbeat_file)
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._boot_time = datetime.now(timezone.utc)
        self._instance_id = os.getenv("HOSTNAME", "heartbeat-instance")

    # ── Lifecycle ─────────────────────────────────────────────────

    async def start(self):
        """Start the heartbeat scheduler."""
        if not HEARTBEAT_ENABLED:
            logger.info("[HEARTBEAT] Disabled by HEARTBEAT_ENABLED=false")
            return

        self._running = True
        self._boot_time = datetime.now(timezone.utc)
        self._task = asyncio.create_task(self._scheduler_loop())
        logger.info(
            f"[HEARTBEAT] Started. Schedule: {HEARTBEAT_SCHEDULE}, "
            f"Quiet hours: {QUIET_START:02d}:00-{QUIET_END:02d}:00"
        )

    async def stop(self):
        """Stop the heartbeat scheduler."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("[HEARTBEAT] Stopped")

    # ── Scheduler Loop ────────────────────────────────────────────

    async def _scheduler_loop(self):
        """Main loop — checks every 60 seconds if a heartbeat should fire."""
        while self._running:
            try:
                await self._check_and_execute()
            except Exception as e:
                logger.error(f"[HEARTBEAT] Scheduler error: {e}", exc_info=True)

            # Check every 60 seconds
            await asyncio.sleep(60)

    async def _check_and_execute(self):
        """Check if now matches a scheduled time and execute if so."""
        from zoneinfo import ZoneInfo

        now = datetime.now(ZoneInfo("America/New_York"))
        current_time = now.strftime("%H:%M")
        scheduled_date_et = now.date()

        # Check each scheduled time
        for scheduled_time in HEARTBEAT_SCHEDULE:
            if self._is_within_tolerance(current_time, scheduled_time):
                slot_id = await self._claim_slot(scheduled_date_et, scheduled_time)
                if slot_id is None:
                    logger.debug(f"[HEARTBEAT] Slot already claimed: {scheduled_date_et} {scheduled_time}")
                    continue

                await self._execute_heartbeat(slot_id, scheduled_time, now)
                break  # Only one heartbeat per check cycle

    def _is_within_tolerance(self, current: str, scheduled: str) -> bool:
        """Check if current time is within tolerance of scheduled time."""
        curr_h, curr_m = map(int, current.split(":"))
        sched_h, sched_m = map(int, scheduled.split(":"))
        curr_minutes = curr_h * 60 + curr_m
        sched_minutes = sched_h * 60 + sched_m
        return abs(curr_minutes - sched_minutes) <= SCHEDULE_TOLERANCE_MINUTES

    async def _claim_slot(self, scheduled_date_et, scheduled_time: str) -> str | None:
        """Attempt to claim a slot. Returns slot row id if claimed, else None."""
        from app.database import get_db_session

        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    INSERT INTO heartbeat_log
                        (scheduled_date_et, scheduled_time, status, started_at, instance_id)
                    VALUES
                        (:scheduled_date_et, :scheduled_time, 'running', NOW(), :instance_id)
                    ON CONFLICT (scheduled_date_et, scheduled_time) DO NOTHING
                    RETURNING id
                """),
                {
                    "scheduled_date_et": scheduled_date_et,
                    "scheduled_time": scheduled_time,
                    "instance_id": self._instance_id,
                },
            )
            row = result.fetchone()
            await db.commit()

        return str(row.id) if row else None

    # ── Heartbeat Execution ───────────────────────────────────────

    async def _execute_heartbeat(self, slot_id: str, scheduled_time: str, now: datetime):
        """Execute a claimed heartbeat slot and finalize the DB row."""
        start_ms = time.monotonic()

        # Check quiet hours
        if self._is_quiet_hours(now):
            await self._finalize_slot(
                slot_id=slot_id,
                status="skipped_quiet",
                skip_reason=f"Quiet hours ({QUIET_START:02d}:00-{QUIET_END:02d}:00)",
                duration_ms=0,
            )
            logger.debug(f"[HEARTBEAT] Skipped {scheduled_time} — quiet hours")
            return

        # Check boot grace period
        seconds_since_boot = (datetime.now(timezone.utc) - self._boot_time).total_seconds()
        if seconds_since_boot < BOOT_GRACE_MINUTES * 60:
            await self._finalize_slot(
                slot_id=slot_id,
                status="skipped_boot",
                skip_reason=f"Boot grace period ({seconds_since_boot:.0f}s since start)",
                duration_ms=0,
            )
            logger.debug(f"[HEARTBEAT] Skipped {scheduled_time} — boot grace period")
            return

        # Check active conversation
        if await self._is_active_conversation():
            await self._finalize_slot(
                slot_id=slot_id,
                status="skipped_active",
                skip_reason="Active conversation detected",
                duration_ms=0,
            )
            logger.info(f"[HEARTBEAT] Skipped {scheduled_time} — active conversation")
            return

        # Load checklist
        checklist = self._load_heartbeat_file()
        checklist_hash = hashlib.sha256(checklist.encode()).hexdigest() if checklist else None

        if not checklist:
            logger.warning("[HEARTBEAT] No HEARTBEAT.md found — skipping")
            await self._finalize_slot(
                slot_id=slot_id,
                status="error",
                error_message="HEARTBEAT.md not found",
                duration_ms=0,
            )
            return

        # Build the heartbeat prompt
        prompt = self._build_prompt(checklist, now, scheduled_time)

        # Run coordinator
        logger.info(f"[HEARTBEAT] Executing {scheduled_time} heartbeat...")

        try:
            response, tool_count, notification_count = await asyncio.wait_for(
                self._run_coordinator(prompt),
                timeout=HEARTBEAT_TIMEOUT_SECONDS,
            )

            duration_ms = int((time.monotonic() - start_ms) * 1000)
            notification_count = min(notification_count, MAX_NOTIFICATIONS_PER_HEARTBEAT)

            if response.strip() == "HEARTBEAT_OK":
                status = "ok"
                logger.info(
                    f"[HEARTBEAT] {scheduled_time} complete — nothing needs attention "
                    f"({duration_ms}ms, {tool_count} tool calls)"
                )
            else:
                status = "notified"
                logger.info(
                    f"[HEARTBEAT] {scheduled_time} complete — {notification_count} notification(s) sent "
                    f"({duration_ms}ms, {tool_count} tool calls)"
                )

            await self._finalize_slot(
                slot_id=slot_id,
                status=status,
                checklist_hash=checklist_hash,
                response_summary=self._sanitize_log_text(response[:1000]),
                notifications_sent=notification_count,
                tool_calls_made=tool_count,
                duration_ms=duration_ms,
            )

        except asyncio.TimeoutError:
            duration_ms = int((time.monotonic() - start_ms) * 1000)
            await self._finalize_slot(
                slot_id=slot_id,
                status="timeout",
                checklist_hash=checklist_hash,
                error_message=f"Coordinator timed out after {HEARTBEAT_TIMEOUT_SECONDS}s",
                duration_ms=duration_ms,
            )
            logger.warning(f"[HEARTBEAT] {scheduled_time} timed out after {HEARTBEAT_TIMEOUT_SECONDS}s")
        except Exception as e:
            duration_ms = int((time.monotonic() - start_ms) * 1000)
            logger.error(f"[HEARTBEAT] {scheduled_time} failed: {e}", exc_info=True)
            await self._finalize_slot(
                slot_id=slot_id,
                status="error",
                checklist_hash=checklist_hash,
                error_message=self._sanitize_log_text(str(e)[:500]),
                duration_ms=duration_ms,
            )

    # ── Coordinator Integration ───────────────────────────────────

    def _build_prompt(self, checklist: str, now: datetime, scheduled_time: str) -> str:
        """Build the heartbeat prompt for the coordinator."""
        time_label = {
            "09:00": "Morning",
            "12:00": "Midday",
            "17:00": "End of Day",
            "21:00": "Evening",
        }.get(scheduled_time, scheduled_time)

        return (
            f"[HEARTBEAT CHECK — {time_label} ({now.strftime('%I:%M %p %Z, %A %B %d')})]\n\n"
            f"This is an automated background check-in. You are NOT in a conversation with Patrick. "
            f"Review the checklist below, use your tools to investigate, and either:\n"
            f"- Call `send_notification` for each item that needs Patrick's attention\n"
            f"- Respond with exactly HEARTBEAT_OK if nothing needs attention\n\n"
            f"Do NOT infer tasks from prior conversations. Only act on what's in the checklist "
            f"and what you discover through your tools right now.\n\n"
            f"---\n\n"
            f"{checklist}"
        )

    async def _run_coordinator(self, prompt: str) -> tuple[str, int, int]:
        """
        Run the coordinator with the heartbeat prompt in background mode.

        Returns: (response_text, tool_call_count, notification_count)

        Required behavior:
        - Reuse the same ReAct/tool execution stack as /api/chat (single source of truth)
        - Disable streaming and avoid creating/updating conversations table entries
        - Restrict tool access to `HEARTBEAT_ALLOWED_TOOLS` (must include send_notification)
        - Return accurate counts for all tools and send_notification calls
        - On timeout, cancel loop execution and return control to scheduler quickly

        Recommended implementation:
            from app.services.coordinator_runtime import run_background_react
            return await run_background_react(
                user_id=HEARTBEAT_USER_ID,
                prompt=prompt,
                source="heartbeat",
                create_conversation=False,
                stream=False,
                max_iterations=15,
            )

        Do not call HTTP endpoints internally for this path.
        """
        raise NotImplementedError("Hook into shared coordinator runtime")

    # ── Active Conversation Detection ─────────────────────────────

    async def _is_active_conversation(self) -> bool:
        """Check if Patrick is in an active conversation (last USER message within threshold)."""
        from app.database import get_db_session

        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT MAX(created_at) as last_message
                    FROM messages
                    WHERE conversation_id IN (
                        SELECT id FROM conversations 
                        WHERE user_id = :user_id
                    )
                      AND role = 'user'
                """),
                {"user_id": HEARTBEAT_USER_ID},
            )
            row = result.fetchone()

        if not row or not row.last_message:
            return False

        last_message = row.last_message
        if last_message.tzinfo is None:
            last_message = last_message.replace(tzinfo=timezone.utc)

        age = datetime.now(timezone.utc) - last_message
        is_active = age < timedelta(minutes=ACTIVE_CONVERSATION_MINUTES)

        if is_active:
            logger.debug(f"[HEARTBEAT] Active conversation detected (last message {age.seconds}s ago)")

        return is_active

    # ── Helpers ────────────────────────────────────────────────────

    def _is_quiet_hours(self, now: datetime) -> bool:
        """Check if current time is in quiet hours."""
        hour = now.hour
        if QUIET_START > QUIET_END:  # Spans midnight (e.g., 23 to 8)
            return hour >= QUIET_START or hour < QUIET_END
        return QUIET_START <= hour < QUIET_END

    def _load_heartbeat_file(self) -> str:
        """Load HEARTBEAT.md from disk."""
        if self.heartbeat_file.exists():
            return self.heartbeat_file.read_text()
        return ""

    def _sanitize_log_text(self, value: str | None) -> str | None:
        """Best-effort redaction for sensitive strings before persistence."""
        if not value:
            return value

        sanitized = value
        # Keep this conservative; add patterns as needed.
        sanitized = sanitized.replace("@", " [at] ")
        return sanitized

    # ── Logging ────────────────────────────────────────────────────

    async def _finalize_slot(
        self,
        slot_id: str,
        status: str,
        skip_reason: str | None = None,
        checklist_hash: str | None = None,
        response_summary: str | None = None,
        notifications_sent: int = 0,
        tool_calls_made: int = 0,
        duration_ms: int = 0,
        error_message: str | None = None,
    ):
        """Finalize a claimed slot row in heartbeat_log."""
        from app.database import get_db_session

        try:
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        UPDATE heartbeat_log
                        SET
                            status = :status,
                            skip_reason = :skip_reason,
                            checklist_hash = :checklist_hash,
                            response_summary = :response_summary,
                            notifications_sent = :notifications_sent,
                            tool_calls_made = :tool_calls_made,
                            duration_ms = :duration_ms,
                            error_message = :error_message,
                            executed_at = NOW()
                        WHERE id = :slot_id
                    """),
                    {
                        "slot_id": slot_id,
                        "status": status,
                        "skip_reason": skip_reason,
                        "checklist_hash": checklist_hash,
                        "response_summary": self._sanitize_log_text(response_summary),
                        "notifications_sent": notifications_sent,
                        "tool_calls_made": tool_calls_made,
                        "duration_ms": duration_ms,
                        "error_message": self._sanitize_log_text(error_message),
                    },
                )
                await db.commit()
        except Exception as e:
            logger.error(f"[HEARTBEAT] Failed to finalize slot {slot_id}: {e}")


# ── Singleton ─────────────────────────────────────────────────────

_heartbeat_service: HeartbeatService | None = None


def get_heartbeat_service() -> HeartbeatService:
    global _heartbeat_service
    if _heartbeat_service is None:
        _heartbeat_service = HeartbeatService()
    return _heartbeat_service
```

---

## Integration with main.py

Add heartbeat startup/shutdown to the existing `lifespan` function.

Recommended guardrails:
- Gate startup behind `HEARTBEAT_ENABLED=true` so local/test environments can disable it
- Environment contract: default `false` in local/test, explicitly set `true` in production
- Keep DB slot-claim logic enabled even in single-instance mode
- Multi-worker/multi-instance deployments are safe only because slot claim is DB-enforced

**Before the `yield` statement** (after MCP initialization, around line 226):

```python
    # Start Heartbeat Service
    try:
        from app.services.heartbeat_service import get_heartbeat_service

        heartbeat = get_heartbeat_service()
        await heartbeat.start()
        logger.info("[HEARTBEAT] Heartbeat service started")
        print("[HEARTBEAT] Heartbeat service started")
    except Exception as e:
        logger.warning(f"[HEARTBEAT] Failed to start: {e}")
        print(f"[HEARTBEAT] Failed to start: {e}")
```

**After the `yield` statement** (in the shutdown section):

```python
    # Stop Heartbeat Service
    try:
        from app.services.heartbeat_service import get_heartbeat_service

        heartbeat = get_heartbeat_service()
        await heartbeat.stop()
        logger.info("[HEARTBEAT] Heartbeat service stopped")
    except Exception as e:
        logger.warning(f"[HEARTBEAT] Heartbeat cleanup error: {e}")
```

---

## Admin Endpoint (Recommended)

**File**: Add to `margot-backend/app/routers/admin.py`

```python
from fastapi import Depends

# Use the same admin auth dependency already used on other /api/admin routes.

@router.get("/heartbeat/status", dependencies=[Depends(require_admin_key)])
async def heartbeat_status():
    """Get heartbeat service status and recent execution log."""
    from app.services.heartbeat_service import get_heartbeat_service
    from app.database import get_db_session

    service = get_heartbeat_service()

    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT scheduled_date_et, scheduled_time, status, skip_reason,
                       notifications_sent, tool_calls_made, duration_ms,
                       executed_at, error_message, instance_id
                FROM heartbeat_log
                ORDER BY executed_at DESC
                LIMIT 20
            """)
        )
        recent = [dict(row._mapping) for row in result.fetchall()]

        today_result = await db.execute(
            text("""
                SELECT scheduled_time, status
                FROM heartbeat_log
                WHERE scheduled_date_et = (NOW() AT TIME ZONE 'America/New_York')::date
                ORDER BY scheduled_time ASC
            """)
        )
        slots_today = [dict(row._mapping) for row in today_result.fetchall()]

    return {
        "running": service._running,
        "schedule": ["09:00", "12:00", "17:00", "21:00"],
        "quiet_hours": "00:00-09:00 ET",
        "slots_today": slots_today,
        "recent_executions": recent,
    }
```

---

## Testing

```bash
# 1. Run migration
cd margot-backend && alembic upgrade head

# 1a. Verify unique slot constraint exists
psql -U margot -d margot_db -c "\d heartbeat_log"

# 2. Create HEARTBEAT.md
# File should already exist from this ticket — verify:
cat margot-backend/prompts/HEARTBEAT.md

# 3. Start backend and verify heartbeat service starts (with feature flag)
# Look for in logs:
#   [HEARTBEAT] Started. Schedule: ['09:00', '12:00', '17:00', '21:00'], Quiet hours: 00:00-09:00

# 4. Manual trigger for testing (add temporary method or adjust schedule)
# Easiest approach: temporarily add current time to HEARTBEAT_SCHEDULE
# Or add a test endpoint:
#   POST /api/admin/heartbeat/trigger
# Policy: admin-only, disabled in production by default unless explicitly enabled.

# 5. Verify exactly-once behavior with concurrent triggers
# Fire two concurrent manual triggers for same slot/date and verify one claim row only.

# 6. Check heartbeat log
psql -U margot -d margot_db -c "SELECT scheduled_date_et, scheduled_time, status, notifications_sent, duration_ms, executed_at, instance_id FROM heartbeat_log ORDER BY executed_at DESC NULLS LAST LIMIT 10;"

# 7. Check admin endpoint (authenticated)
curl -H "X-Admin-Key: $ADMIN_API_KEY" http://localhost:8000/api/admin/heartbeat/status | python3 -m json.tool

# 8. Verify skip behavior
# - Send a chat message, then trigger heartbeat → should skip (active conversation)
# - Trigger during quiet hours → should skip
# - Trigger right after boot → should skip (grace period)

# 9. Verify timeout behavior
# - Temporarily force coordinator call > HEARTBEAT_TIMEOUT_SECONDS
# - Confirm status=timeout and scheduler continues running

# 10. Verify log redaction and truncation
# - Confirm response_summary/error_message are sanitized and <= limits

# 11. Verify notification cap
# - Checklist intentionally requests > MAX_NOTIFICATIONS_PER_HEARTBEAT
# - Confirm capped sends and logged count

# 12. Verify allowlist enforcement
# - Prompt attempts to call disallowed tools
# - Confirm heartbeat runtime blocks tool call and logs controlled error

# 13. Verify stale-running recovery
# - Insert synthetic row with status='running' and old started_at
# - Run scheduler/sweeper and confirm row finalized to timeout

# 14. Verify no-backfill behavior
# - Simulate process down through a slot window, then restart
# - Confirm missed slot is not executed retroactively

# 15. Verify active-conversation query semantics
# - Create recent assistant/tool message but old user message
# - Confirm heartbeat does NOT skip unless recent user message exists

# 16. Verify timezone boundary behavior
# - Test around 08:59, 09:00, 09:05 ET and DST transition day
# - Confirm slot matching and quiet-hour logic stay correct
```

---

## Implementation Notes

### Coordinator Integration (The Main Task)

Coordinator integration is a mandatory subtask and must be completed before merge.

Required implementation contract:

1. Reuse the same ReAct + tool runtime used by `chat.py` (single shared engine)
2. Provide non-streaming execution with no conversation persistence side effects
3. Heartbeat coordinator call must include:
   - Heartbeat allowlisted tools (must include `send_notification`)
   - Non-streaming execution (collect final response only)
   - Tool call counting (track how many tools were called, how many were `send_notification`)
   - The same user_id context as a normal chat (for tool authentication)
4. Heartbeat must NOT create a conversation in `conversations` table
5. Enforce coordinator timeout and return `timeout` status without crashing scheduler loop
6. Add a dedicated unit/integration test that proves `send_notification` can be called from heartbeat context
7. Do not route through internal HTTP (`/api/chat`) for heartbeat execution
8. Enforce heartbeat tool allowlist at runtime (`source="heartbeat"`)
9. Notification cap must be enforced before tool execution, not only in final logging
10. Timeout path must cancel further tool steps; partial side effects are allowed only for calls completed before cancellation

### Tool Access Policy (Required)

- Heartbeat runs with a restricted allowlist, not unconstrained coordinator tools
- If model requests a disallowed tool, runtime must reject with structured error and continue/finish safely
- Keep `send_notification` enabled; block write/destructive tools unrelated to monitoring

### Redaction Policy (Required)

- Redact persisted log content for:
  - Email addresses
  - Phone numbers
  - Calendar titles/descriptions
  - Long free-text snippets from message bodies
- Apply redaction to both `response_summary` and `error_message`
- Persist truncated, sanitized strings only; never persist raw payloads from mailbox/calendar tools

### Coding Agent Guardrails (Claude Code Handoff)

- Implement only what this ticket specifies; do not rename tables/columns without explicit note
- If coordinator wiring is unclear, stop and inspect `chat.py` + shared runtime before coding
- Preserve existing admin auth patterns instead of inventing new auth paths
- Add tests first for race/timeout/DST boundaries to avoid accidental behavior drift

### Known Runtime Tripwires (Do This Exactly)

1. **SQLAlchemy bind params + Postgres casts**
   - Do not use `:id::uuid` style binds in SQLAlchemy text queries.
   - Use `CAST(:id AS uuid)` / `CAST(:corr_id AS uuid)`.
2. **Stale claim sweeper null handling**
   - Use `COALESCE(started_at, claimed_at)` when detecting stale `running` rows.
3. **Quiet-hours check source**
   - Use current ET wall-clock hour (`now.hour`), not scheduled slot hour.
4. **Admin auth status code behavior**
   - For key header checks, use optional header extraction and return `401` for missing/invalid keys.
   - Avoid required-header `422` behavior for auth failures.
5. **Tool cache availability**
   - Heartbeat runtime must handle empty tool cache by initializing then retrying.
6. **No internal HTTP loopback**
   - Do not call `/api/chat` from heartbeat. Reuse runtime helpers directly.
7. **No conversation persistence side effects**
   - Heartbeat must not create/update `conversations` or `messages` rows.
8. **`send_notification` execution context**
   - Always pass heartbeat user_id context when invoking tool calls.

### Timezone Handling

The schedule runs on **Eastern Time** (America/New_York) since that's Patrick's timezone. The `zoneinfo` module (Python 3.9+) handles DST transitions automatically.

### Cost Estimate

At 4 heartbeats/day with Grok 4.1 Fast:
- Base call (checklist + system prompt): ~2K tokens input
- If tools are called: ~500-2K additional tokens per tool
- Typical heartbeat with 2-3 tool calls: ~5K tokens total
- Monthly estimate: ~600K tokens (~$0.36 at Grok's free tier pricing)
- Most heartbeats will be HEARTBEAT_OK with 0-1 tool calls

### Ops Hardening (Required)

- **Retention**: Add scheduled cleanup job to remove heartbeat rows older than 90 days (or archive to cold storage)
- **Metrics**: Emit counters/gauges for `heartbeat_executed_total`, `heartbeat_error_total`, `heartbeat_timeout_total`, `heartbeat_notifications_total`, `heartbeat_duration_ms`
- **Alerting**: Trigger alert on any of:
  - 2+ consecutive `error/timeout` results
  - No successful heartbeat in 24 hours
  - Notification volume anomaly (e.g., >10 in 1 hour)
- **Runbook**: Document how to disable (`HEARTBEAT_ENABLED=false`), inspect, and recover slots

---

## Success Criteria

- [ ] Migration runs cleanly
- [ ] Migration ensures `pgcrypto` extension exists for `gen_random_uuid()`
- [ ] Unique DB constraint enforces one slot/day row (`scheduled_date_et + scheduled_time`)
- [ ] HEARTBEAT.md exists and is loaded correctly
- [ ] Heartbeat service starts with backend and appears in logs
- [ ] Feature flag contract works (`HEARTBEAT_ENABLED` off by default outside prod)
- [ ] Heartbeats fire at scheduled times (9am, 12pm, 5pm, 9pm ET)
- [ ] Quiet hours are respected (midnight-9am)
- [ ] Active conversations cause heartbeat to skip
- [ ] Active conversation check uses last **user** message only
- [ ] Boot grace period prevents immediate firing
- [ ] Each scheduled time executes exactly once per day across multi-instance deployments
- [ ] Missed slots are not backfilled after restart
- [ ] Stale `running` slots are recovered to `timeout` by sweeper logic
- [ ] Coordinator reads checklist and uses tools appropriately
- [ ] Heartbeat runtime enforces explicit tool allowlist
- [ ] `send_notification` is called when items need attention
- [ ] HEARTBEAT_OK is returned when nothing needs attention
- [ ] Coordinator timeout is enforced and logged as `timeout`
- [ ] Notification cap/rate-limit protection works
- [ ] Sensitive data is redacted from persisted summaries/errors
- [ ] All executions are finalized in `heartbeat_log` table
- [ ] Admin endpoint is auth-protected and returns current status and recent history
- [ ] Manual trigger endpoint (if present) is admin-only and disabled in production by default
- [ ] Timezone boundary tests pass, including DST transition cases

---

## Go/No-Go Release Gates

- Exactly-once concurrent claim test passes (two workers, one slot row)
- Timeout test proves scheduler survives hung coordinator calls
- Notification flood test proves cap/rate-limit enforcement at execution layer
- Redaction test proves no raw PII is persisted in heartbeat log fields
- Auth test proves heartbeat admin endpoints reject unauthenticated access

---

## Rollback

- Remove heartbeat startup/shutdown from `main.py` lifespan
- Downgrade migration: `cd margot-backend && alembic downgrade 011_add_notification_tables`
- Delete `app/services/heartbeat_service.py`
- Delete `prompts/HEARTBEAT.md`
- Remove admin endpoint additions
- No other files affected
