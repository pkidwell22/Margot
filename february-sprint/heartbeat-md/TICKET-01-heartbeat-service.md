# TICKET-01: Heartbeat Service — Proactive Background Check-Ins

**Priority**: High (enables proactive AI behavior)
**Effort**: 60 minutes
**Risk**: Medium (new background service, touches coordinator flow)
**Status**: Ready for Implementation
**Depends on**: TICKET-01 (NotificationService), TICKET-03 (send_notification tool)

---

## Overview

Give Margot the ability to wake up on her own at scheduled times throughout the day, check a standing list of instructions (`HEARTBEAT.md`), use the full tool set to investigate, and proactively notify Patrick via `send_notification` when something needs attention. If nothing needs attention, she logs `HEARTBEAT_OK` and goes back to sleep.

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
- Skip if Patrick is in an active conversation (last message within 10 minutes)
- Skip if backend just started (grace period of 2 minutes after boot to let MCP clients initialize)

---

## Database Schema

### New Table

```sql
-- Heartbeat execution log
CREATE TABLE IF NOT EXISTS heartbeat_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scheduled_time VARCHAR(10) NOT NULL,  -- '09:00', '12:00', '17:00', '21:00'
    executed_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    status VARCHAR(50) NOT NULL,  -- 'ok', 'notified', 'skipped_active', 'skipped_quiet', 'skipped_boot', 'error'
    skip_reason VARCHAR(255),
    checklist_hash VARCHAR(64),  -- SHA256 of HEARTBEAT.md at execution time
    response_summary TEXT,  -- Truncated coordinator response (max 1000 chars)
    notifications_sent INTEGER DEFAULT 0,
    tool_calls_made INTEGER DEFAULT 0,
    duration_ms INTEGER,
    error_message TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_heartbeat_log_executed 
    ON heartbeat_log(executed_at DESC);
CREATE INDEX IF NOT EXISTS idx_heartbeat_log_status 
    ON heartbeat_log(status);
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
    op.create_table(
        'heartbeat_log',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('scheduled_time', sa.String(10), nullable=False),  # '09:00', '12:00', '17:00', '21:00'
        sa.Column('executed_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('status', sa.String(50), nullable=False),  # ok, notified, skipped_active, skipped_quiet, skipped_boot, error
        sa.Column('skip_reason', sa.String(255), nullable=True),
        sa.Column('checklist_hash', sa.String(64), nullable=True),  # SHA256 prefix of HEARTBEAT.md
        sa.Column('response_summary', sa.Text(), nullable=True),  # Truncated coordinator response
        sa.Column('notifications_sent', sa.Integer(), server_default='0'),
        sa.Column('tool_calls_made', sa.Integer(), server_default='0'),
        sa.Column('duration_ms', sa.Integer(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_index('idx_heartbeat_log_executed', 'heartbeat_log', ['executed_at'], postgresql_using='btree')
    op.create_index('idx_heartbeat_log_status', 'heartbeat_log', ['status'])


def downgrade() -> None:
    op.drop_index('idx_heartbeat_log_status', table_name='heartbeat_log')
    op.drop_index('idx_heartbeat_log_executed', table_name='heartbeat_log')
    op.drop_table('heartbeat_log')
```

---

## HEARTBEAT.md Checklist

**File**: `margot-backend/prompts/HEARTBEAT.md`

This file is read fresh from disk on every heartbeat execution. Patrick edits this to change what Margot checks — no code changes needed.

```markdown
# Heartbeat Checklist

You are running a scheduled background check-in. Review the items below and determine if anything needs Patrick's attention. Use your full tool set to investigate.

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
import json
import logging
import time
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from sqlalchemy import text

logger = logging.getLogger(__name__)

# Patrick's user ID
HEARTBEAT_USER_ID = "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e"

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
        self._fired_today: set[str] = set()  # Track which times already fired today
        self._last_fire_date: Optional[str] = None  # Reset _fired_today on new day

    # ── Lifecycle ─────────────────────────────────────────────────

    async def start(self):
        """Start the heartbeat scheduler."""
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
        current_date = now.strftime("%Y-%m-%d")

        # Reset fired set on new day
        if self._last_fire_date != current_date:
            self._fired_today = set()
            self._last_fire_date = current_date

        # Check each scheduled time
        for scheduled_time in HEARTBEAT_SCHEDULE:
            if scheduled_time in self._fired_today:
                continue

            if self._is_within_tolerance(current_time, scheduled_time):
                self._fired_today.add(scheduled_time)
                await self._execute_heartbeat(scheduled_time, now)
                break  # Only one heartbeat per check cycle

    def _is_within_tolerance(self, current: str, scheduled: str) -> bool:
        """Check if current time is within tolerance of scheduled time."""
        curr_h, curr_m = map(int, current.split(":"))
        sched_h, sched_m = map(int, scheduled.split(":"))
        curr_minutes = curr_h * 60 + curr_m
        sched_minutes = sched_h * 60 + sched_m
        return abs(curr_minutes - sched_minutes) <= SCHEDULE_TOLERANCE_MINUTES

    # ── Heartbeat Execution ───────────────────────────────────────

    async def _execute_heartbeat(self, scheduled_time: str, now: datetime):
        """Execute a single heartbeat check."""
        start_ms = time.monotonic()

        # Check quiet hours
        if self._is_quiet_hours(now):
            await self._log_heartbeat(
                scheduled_time=scheduled_time,
                status="skipped_quiet",
                skip_reason=f"Quiet hours ({QUIET_START:02d}:00-{QUIET_END:02d}:00)",
                duration_ms=0,
            )
            logger.debug(f"[HEARTBEAT] Skipped {scheduled_time} — quiet hours")
            return

        # Check boot grace period
        seconds_since_boot = (datetime.now(timezone.utc) - self._boot_time).total_seconds()
        if seconds_since_boot < BOOT_GRACE_MINUTES * 60:
            await self._log_heartbeat(
                scheduled_time=scheduled_time,
                status="skipped_boot",
                skip_reason=f"Boot grace period ({seconds_since_boot:.0f}s since start)",
                duration_ms=0,
            )
            logger.debug(f"[HEARTBEAT] Skipped {scheduled_time} — boot grace period")
            return

        # Check active conversation
        if await self._is_active_conversation():
            await self._log_heartbeat(
                scheduled_time=scheduled_time,
                status="skipped_active",
                skip_reason="Active conversation detected",
                duration_ms=0,
            )
            logger.info(f"[HEARTBEAT] Skipped {scheduled_time} — active conversation")
            return

        # Load checklist
        checklist = self._load_heartbeat_file()
        checklist_hash = hashlib.sha256(checklist.encode()).hexdigest()[:16] if checklist else None

        if not checklist:
            logger.warning("[HEARTBEAT] No HEARTBEAT.md found — skipping")
            await self._log_heartbeat(
                scheduled_time=scheduled_time,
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
            response, tool_count, notification_count = await self._run_coordinator(prompt)

            duration_ms = int((time.monotonic() - start_ms) * 1000)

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

            await self._log_heartbeat(
                scheduled_time=scheduled_time,
                status=status,
                checklist_hash=checklist_hash,
                response_summary=response[:1000],
                notifications_sent=notification_count,
                tool_calls_made=tool_count,
                duration_ms=duration_ms,
            )

        except Exception as e:
            duration_ms = int((time.monotonic() - start_ms) * 1000)
            logger.error(f"[HEARTBEAT] {scheduled_time} failed: {e}", exc_info=True)
            await self._log_heartbeat(
                scheduled_time=scheduled_time,
                status="error",
                checklist_hash=checklist_hash,
                error_message=str(e)[:500],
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
        Run the coordinator with the heartbeat prompt.

        Returns: (response_text, tool_call_count, notification_count)

        Implementation note: This needs to call the same coordinator/ReAct loop
        used by the chat endpoint, but in a non-streaming, silent mode.
        The coordinator should have access to the full tool set including
        send_notification.

        The exact integration depends on how chat.py exposes the coordinator.
        Options (pick whichever fits cleanest):

        Option A — Import and call the coordinator directly:
            from app.services.coordinator import Coordinator
            coordinator = Coordinator()
            response = await coordinator.run(prompt, user_id=HEARTBEAT_USER_ID, silent=True)

        Option B — Call the chat endpoint internally:
            (less clean but guaranteed to use exact same code path)

        Option C — Extract the ReAct loop into a shared function:
            from app.services.react_loop import run_react_loop
            response = await run_react_loop(prompt, tools=all_tools, ...)

        For now, stub this out and finalize during implementation based on
        the actual coordinator architecture.
        """
        # TODO: Implement coordinator integration
        # This is the main integration point — connect to the existing
        # ReAct loop with full tool access.
        #
        # Track tool calls and count how many were send_notification
        # to populate the return values.
        raise NotImplementedError(
            "Coordinator integration — implement based on actual chat.py architecture"
        )

    # ── Active Conversation Detection ─────────────────────────────

    async def _is_active_conversation(self) -> bool:
        """Check if Patrick is in an active conversation (last message within threshold)."""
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

    # ── Logging ────────────────────────────────────────────────────

    async def _log_heartbeat(
        self,
        scheduled_time: str,
        status: str,
        skip_reason: str | None = None,
        checklist_hash: str | None = None,
        response_summary: str | None = None,
        notifications_sent: int = 0,
        tool_calls_made: int = 0,
        duration_ms: int = 0,
        error_message: str | None = None,
    ):
        """Log heartbeat execution to the database."""
        from app.database import get_db_session

        try:
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        INSERT INTO heartbeat_log 
                            (id, scheduled_time, status, skip_reason, checklist_hash,
                             response_summary, notifications_sent, tool_calls_made,
                             duration_ms, error_message)
                        VALUES 
                            (:id, :scheduled_time, :status, :skip_reason, :checklist_hash,
                             :response_summary, :notifications_sent, :tool_calls_made,
                             :duration_ms, :error_message)
                    """),
                    {
                        "id": str(uuid.uuid4()),
                        "scheduled_time": scheduled_time,
                        "status": status,
                        "skip_reason": skip_reason,
                        "checklist_hash": checklist_hash,
                        "response_summary": response_summary,
                        "notifications_sent": notifications_sent,
                        "tool_calls_made": tool_calls_made,
                        "duration_ms": duration_ms,
                        "error_message": error_message,
                    },
                )
                await db.commit()
        except Exception as e:
            logger.error(f"[HEARTBEAT] Failed to log heartbeat: {e}")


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

## Admin Endpoint (Optional but Useful)

**File**: Add to `margot-backend/app/routers/admin.py`

```python
@router.get("/heartbeat/status")
async def heartbeat_status():
    """Get heartbeat service status and recent execution log."""
    from app.services.heartbeat_service import get_heartbeat_service
    from app.database import get_db_session

    service = get_heartbeat_service()

    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT scheduled_time, status, skip_reason, 
                       notifications_sent, tool_calls_made, duration_ms,
                       executed_at, error_message
                FROM heartbeat_log
                ORDER BY executed_at DESC
                LIMIT 20
            """)
        )
        recent = [dict(row._mapping) for row in result.fetchall()]

    return {
        "running": service._running,
        "schedule": ["09:00", "12:00", "17:00", "21:00"],
        "quiet_hours": "00:00-09:00 ET",
        "fired_today": list(service._fired_today),
        "recent_executions": recent,
    }
```

---

## Testing

```bash
# 1. Run migration
cd margot-backend && alembic upgrade head

# 2. Create HEARTBEAT.md
# File should already exist from this ticket — verify:
cat margot-backend/prompts/HEARTBEAT.md

# 3. Start backend and verify heartbeat service starts
# Look for in logs:
#   [HEARTBEAT] Started. Schedule: ['09:00', '12:00', '17:00', '21:00'], Quiet hours: 00:00-09:00

# 4. Manual trigger for testing (add temporary method or adjust schedule)
# Easiest approach: temporarily add current time to HEARTBEAT_SCHEDULE
# Or add a test endpoint:
#   POST /api/admin/heartbeat/trigger

# 5. Check heartbeat log
psql -U margot -d margot_db -c "SELECT scheduled_time, status, notifications_sent, duration_ms, executed_at FROM heartbeat_log ORDER BY executed_at DESC LIMIT 10;"

# 6. Check admin endpoint
curl http://localhost:8000/api/admin/heartbeat/status | python3 -m json.tool

# 7. Verify skip behavior
# - Send a chat message, then trigger heartbeat → should skip (active conversation)
# - Trigger during quiet hours → should skip
# - Trigger right after boot → should skip (grace period)
```

---

## Implementation Notes

### Coordinator Integration (The Main Task)

The `_run_coordinator` method is intentionally stubbed because the exact integration depends on how `chat.py` structures the ReAct loop. During implementation, the developer should:

1. Examine `chat.py` to understand how the coordinator is invoked
2. Either extract the ReAct loop into a reusable function, or create a lightweight non-streaming path
3. The heartbeat coordinator call needs:
   - Full tool set (all 132+ tools including `send_notification`)
   - Non-streaming execution (no SSE, just collect the final response)
   - Tool call counting (track how many tools were called, how many were `send_notification`)
   - The same user_id context as a normal chat (for tool authentication)
4. The heartbeat should NOT create a conversation in the conversations table — it's a background operation, not a chat session

### Timezone Handling

The schedule runs on **Eastern Time** (America/New_York) since that's Patrick's timezone. The `zoneinfo` module (Python 3.9+) handles DST transitions automatically.

### Cost Estimate

At 4 heartbeats/day with Grok 4.1 Fast:
- Base call (checklist + system prompt): ~2K tokens input
- If tools are called: ~500-2K additional tokens per tool
- Typical heartbeat with 2-3 tool calls: ~5K tokens total
- Monthly estimate: ~600K tokens (~$0.36 at Grok's free tier pricing)
- Most heartbeats will be HEARTBEAT_OK with 0-1 tool calls

---

## Success Criteria

- [ ] Migration runs cleanly
- [ ] HEARTBEAT.md exists and is loaded correctly
- [ ] Heartbeat service starts with backend and appears in logs
- [ ] Heartbeats fire at scheduled times (9am, 12pm, 5pm, 9pm ET)
- [ ] Quiet hours are respected (midnight-9am)
- [ ] Active conversations cause heartbeat to skip
- [ ] Boot grace period prevents immediate firing
- [ ] Each scheduled time only fires once per day
- [ ] Coordinator reads checklist and uses tools appropriately
- [ ] `send_notification` is called when items need attention
- [ ] HEARTBEAT_OK is returned when nothing needs attention
- [ ] All executions are logged to `heartbeat_log` table
- [ ] Admin endpoint returns current status and recent history

---

## Rollback

- Remove heartbeat startup/shutdown from `main.py` lifespan
- Downgrade migration: `cd margot-backend && alembic downgrade 011_add_notification_tables`
- Delete `app/services/heartbeat_service.py`
- Delete `prompts/HEARTBEAT.md`
- Remove admin endpoint additions
- No other files affected
