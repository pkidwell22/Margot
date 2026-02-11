# TICKET-04: Heartbeat System — Proactive Monitoring Loop

**Priority**: High (enables proactive notifications)
**Effort**: 60 minutes
**Risk**: Medium (new background service, touches coordinator flow)
**Status**: Ready for Implementation
**Depends on**: TICKET-01 (NotificationService), TICKET-03 (send_notification tool)

---

## Overview

Give Margot the ability to wake up on her own and proactively check on things — email, calendar, analytics, GitHub — without Patrick initiating a conversation. The heartbeat fires at 4 fixed times daily (9am, 12pm, 5pm, 9pm), reads a `HEARTBEAT.md` checklist from disk, runs the coordinator with the full tool set, and delivers notifications via `send_notification` when something needs attention.

Inspired by [Clawdbot's heartbeat system](https://clawd.bot/), adapted for Margot's architecture with PostgreSQL state tracking, fixed schedule (vs interval-based), and active conversation awareness.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     HeartbeatService                             │
│                                                                  │
│  Schedule: 9:00 AM, 12:00 PM, 5:00 PM, 9:00 PM                 │
│  Quiet Hours: 12:00 AM – 9:00 AM                                │
│                                                                  │
│  Every 60s tick:                                                 │
│    1. Is it within ±2 min of a scheduled time?                   │
│    2. Have we already run this slot today?                        │
│    3. Are we in quiet hours?                                     │
│    4. Is Patrick in an active conversation?                      │
│    5. If all clear → execute heartbeat                           │
│                                                                  │
│  Execute:                                                        │
│    1. Read prompts/HEARTBEAT.md from disk                        │
│    2. Build heartbeat prompt with checklist                      │
│    3. Call coordinator with full tool set                         │
│    4. If response != HEARTBEAT_OK → send_notification fired      │
│    5. Log result + update state in PostgreSQL                    │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Database Schema

### New Table

**File**: `margot-backend/migrations/add_heartbeat_state.sql`

```sql
-- Migration: Add heartbeat state tracking
-- Date: 2026-02-XX
-- Ticket: IOS-PUSH-04

BEGIN;

CREATE TABLE IF NOT EXISTS heartbeat_state (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scheduled_time VARCHAR(10) NOT NULL,  -- '09:00', '12:00', '17:00', '21:00'
    executed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    response_type VARCHAR(50) NOT NULL,   -- 'ok', 'notified', 'skipped_active', 'skipped_quiet', 'error'
    response_summary TEXT,                -- Truncated response or skip reason
    tools_used JSONB DEFAULT '[]',        -- Which tools the coordinator called
    duration_ms INTEGER,                  -- How long the heartbeat took
    notifications_sent INTEGER DEFAULT 0, -- How many notifications resulted
    token_usage JSONB DEFAULT '{}',       -- {prompt_tokens, completion_tokens, total_tokens}
    created_date DATE NOT NULL DEFAULT CURRENT_DATE
);

CREATE INDEX idx_heartbeat_date ON heartbeat_state(created_date DESC);
CREATE INDEX idx_heartbeat_slot ON heartbeat_state(created_date, scheduled_time);
```

This gives us:
- Full audit trail of every heartbeat execution
- Cost tracking via token_usage
- Deduplication: query `created_date + scheduled_time` to check if a slot already ran today
- Performance monitoring via duration_ms

---

## HEARTBEAT.md Checklist

**File**: `margot-backend/prompts/HEARTBEAT.md`

This is the file Patrick edits to control what Margot checks. Read fresh from disk on every heartbeat — no restart needed to change behavior.

```markdown
# Heartbeat Checklist

You are running a scheduled heartbeat check. Review the items below and determine if anything needs Patrick's attention. Use the tools available to you to check each item.

## Email
- Check Gmail for any urgent or important unread emails in the last few hours
- Flag anything from clients (Gate Depot, Light Exports) or that looks time-sensitive
- Ignore newsletters, marketing, and routine automated emails

## Calendar
- Check for any meetings or events coming up in the next 2-3 hours
- Alert if there are any scheduling conflicts

## Analytics (if relevant)
- If it's the morning check (9am), glance at Gate Depot and Light Exports GA4/GSC for any significant traffic changes (>20% drop)
- Don't check analytics at every heartbeat — morning only

## GitHub
- Check if any PRs need review on active repositories
- Flag any failed CI/CD runs

## General
- If you notice anything else worth mentioning based on available context, include it
- Keep notifications concise — Patrick doesn't want noise
- If nothing needs attention, respond with exactly: HEARTBEAT_OK
```

---

## HeartbeatService

**File**: `margot-backend/app/services/heartbeat_service.py`

```python
"""Heartbeat service for proactive monitoring and notifications."""
import asyncio
import json
import logging
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from sqlalchemy import text
from app.database import get_db_session

logger = logging.getLogger(__name__)

# Patrick's user ID
HEARTBEAT_USER_ID = "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e"


class HeartbeatService:
    """Scheduled proactive monitoring that wakes the coordinator periodically."""

    SCHEDULE = ["09:00", "12:00", "17:00", "21:00"]  # 9am, 12pm, 5pm, 9pm
    QUIET_START = 0   # Midnight
    QUIET_END = 9     # 9am
    TOLERANCE_MINUTES = 2  # ±2 min window to trigger
    ACTIVE_CONVERSATION_THRESHOLD_MINUTES = 10  # Skip if chatted within last 10 min

    HEARTBEAT_PROMPT = (
        "This is an automated heartbeat check — you are NOT in a conversation with Patrick. "
        "Read the checklist below and use your tools to check each item. "
        "If anything needs Patrick's attention, use the `send_notification` tool to alert him. "
        "You may send multiple notifications if multiple things need attention. "
        "If nothing needs attention, respond with exactly: HEARTBEAT_OK\n\n"
        "Current time: {current_time}\n"
        "Heartbeat slot: {slot}\n\n"
        "---\n\n"
        "{checklist}"
    )

    def __init__(
        self,
        heartbeat_file: str = "prompts/HEARTBEAT.md",
        check_interval_seconds: int = 60,
    ):
        self.heartbeat_file = Path(heartbeat_file)
        self.check_interval = check_interval_seconds
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._last_message_at: Optional[datetime] = None  # Tracks active conversations

    # ── Lifecycle ──────────────────────────────────────────────

    async def start(self):
        """Start the heartbeat check loop."""
        self._running = True
        self._task = asyncio.create_task(self._check_loop())
        logger.info(
            f"[HEARTBEAT] Started — schedule: {self.SCHEDULE}, "
            f"quiet hours: {self.QUIET_START:02d}:00-{self.QUIET_END:02d}:00"
        )

    async def stop(self):
        """Stop the heartbeat check loop."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("[HEARTBEAT] Stopped")

    # ── Active Conversation Tracking ──────────────────────────

    def record_activity(self):
        """Call this from the chat endpoint whenever Patrick sends a message."""
        self._last_message_at = datetime.now(timezone.utc)

    def _is_conversation_active(self) -> bool:
        """Check if Patrick is in an active conversation."""
        if self._last_message_at is None:
            return False
        elapsed = datetime.now(timezone.utc) - self._last_message_at
        return elapsed < timedelta(minutes=self.ACTIVE_CONVERSATION_THRESHOLD_MINUTES)

    # ── Main Loop ─────────────────────────────────────────────

    async def _check_loop(self):
        """Check every 60s if it's time to run a heartbeat."""
        while self._running:
            try:
                await self._maybe_execute()
            except Exception as e:
                logger.error(f"[HEARTBEAT] Check loop error: {e}", exc_info=True)

            await asyncio.sleep(self.check_interval)

    async def _maybe_execute(self):
        """Determine if now is the right time to execute a heartbeat."""
        now = datetime.now()

        # Check quiet hours
        if self._is_quiet_hours(now):
            return

        # Check if we're within tolerance of a scheduled slot
        current_slot = self._get_current_slot(now)
        if current_slot is None:
            return

        # Check if this slot already ran today
        if await self._slot_already_ran(current_slot, now.date()):
            return

        # Check active conversation
        if self._is_conversation_active():
            await self._log_state(
                scheduled_time=current_slot,
                response_type="skipped_active",
                response_summary="Skipped — Patrick is in an active conversation",
            )
            logger.info(f"[HEARTBEAT] Skipping {current_slot} — active conversation")
            return

        # All checks passed — execute
        logger.info(f"[HEARTBEAT] Executing heartbeat for slot {current_slot}")
        await self._execute_heartbeat(current_slot)

    def _is_quiet_hours(self, now: datetime) -> bool:
        """Check if current time falls within quiet hours."""
        hour = now.hour
        if self.QUIET_START > self.QUIET_END:  # Spans midnight
            return hour >= self.QUIET_START or hour < self.QUIET_END
        return self.QUIET_START <= hour < self.QUIET_END

    def _get_current_slot(self, now: datetime) -> Optional[str]:
        """Return the scheduled slot if we're within tolerance, else None."""
        current_minutes = now.hour * 60 + now.minute
        for slot in self.SCHEDULE:
            slot_hour, slot_min = map(int, slot.split(":"))
            slot_minutes = slot_hour * 60 + slot_min
            if abs(current_minutes - slot_minutes) <= self.TOLERANCE_MINUTES:
                return slot
        return None

    async def _slot_already_ran(self, slot: str, date) -> bool:
        """Check if this slot already executed today."""
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT COUNT(*) as cnt FROM heartbeat_state
                    WHERE scheduled_time = :slot
                      AND created_date = :date
                      AND response_type != 'error'
                """),
                {"slot": slot, "date": date},
            )
            row = result.fetchone()
            return row.cnt > 0

    # ── Heartbeat Execution ───────────────────────────────────

    async def _execute_heartbeat(self, slot: str):
        """Run the coordinator with the heartbeat checklist."""
        start_time = time.time()

        # Load checklist from disk
        checklist = self._load_checklist()
        if not checklist:
            logger.warning("[HEARTBEAT] No HEARTBEAT.md found — skipping")
            await self._log_state(
                scheduled_time=slot,
                response_type="error",
                response_summary="HEARTBEAT.md not found",
            )
            return

        # Build the prompt
        now = datetime.now()
        prompt = self.HEARTBEAT_PROMPT.format(
            current_time=now.strftime("%A, %B %d, %Y at %I:%M %p"),
            slot=slot,
            checklist=checklist,
        )

        # Run the coordinator
        try:
            response, tool_calls_made, token_usage = await self._run_coordinator(prompt)
        except Exception as e:
            logger.error(f"[HEARTBEAT] Coordinator execution failed: {e}", exc_info=True)
            await self._log_state(
                scheduled_time=slot,
                response_type="error",
                response_summary=f"Coordinator error: {str(e)[:500]}",
                duration_ms=int((time.time() - start_time) * 1000),
            )
            return

        duration_ms = int((time.time() - start_time) * 1000)

        # Determine result type
        is_ok = response.strip().upper() == "HEARTBEAT_OK"
        # Count notifications sent by checking tool calls
        notifications_sent = sum(
            1 for tc in tool_calls_made if tc.get("name") == "send_notification"
        )

        response_type = "ok" if is_ok else "notified"

        await self._log_state(
            scheduled_time=slot,
            response_type=response_type,
            response_summary=response[:500],
            tools_used=tool_calls_made,
            duration_ms=duration_ms,
            notifications_sent=notifications_sent,
            token_usage=token_usage,
        )

        if is_ok:
            logger.info(f"[HEARTBEAT] {slot} complete — nothing needs attention ({duration_ms}ms)")
        else:
            logger.info(
                f"[HEARTBEAT] {slot} complete — {notifications_sent} notification(s) sent ({duration_ms}ms)"
            )

    def _load_checklist(self) -> str:
        """Read HEARTBEAT.md from disk."""
        if self.heartbeat_file.exists():
            return self.heartbeat_file.read_text()
        return ""

    async def _run_coordinator(self, prompt: str) -> tuple[str, list[dict], dict]:
        """
        Run the coordinator with the heartbeat prompt.

        Returns: (response_text, tool_calls_made, token_usage)

        IMPLEMENTATION NOTE:
        This needs to call the coordinator's ReAct loop the same way the chat
        endpoint does, but non-streaming and without writing to a conversation.
        The exact integration depends on how chat.py structures the coordinator call.

        Two approaches (implementer should choose based on current code structure):

        A) Direct LLM call via llm_service:
           - Build messages array with system prompt + heartbeat prompt
           - Call get_completion() with tools enabled
           - Handle tool calls in a loop (same ReAct pattern as chat.py)
           - Return final text response

        B) Internal HTTP call to chat endpoint:
           - POST to /api/chat with a special heartbeat flag
           - Collect the full SSE response
           - Parse out tool calls and final response
           - Less clean but reuses all existing logic

        Approach A is recommended — it avoids the overhead of HTTP/SSE and gives
        direct access to tool call metadata and token usage.
        """
        # ── APPROACH A: Direct coordinator call ──
        from app.services.llm_service import get_llm_service
        from app.services.memory_manager import get_memory_manager
        from app.mcp.tool_router import get_all_tool_definitions, execute_tool

        llm = get_llm_service()
        memory = get_memory_manager()

        # Load system prompt (same as chat.py uses)
        system_prompt = self._load_system_prompt()

        # Assemble memory context
        memory_context = await memory.get_context(
            user_id=HEARTBEAT_USER_ID,
            query="heartbeat check proactive monitoring",
        )

        # Build messages
        messages = []
        if memory_context:
            messages.append({
                "role": "system",
                "content": f"Memory context:\n{memory_context}",
            })
        messages.append({"role": "user", "content": prompt})

        # Get available tools
        tools = get_all_tool_definitions()

        # ReAct loop (simplified — no streaming needed)
        tool_calls_made = []
        total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        max_iterations = 10

        for iteration in range(max_iterations):
            response = await llm.get_completion(
                messages=messages,
                system_prompt=system_prompt,
                tools=tools,
                temperature=0.3,
            )

            # Track token usage
            usage = response.get("usage", {})
            for key in total_usage:
                total_usage[key] += usage.get(key, 0)

            # Check for tool calls
            tool_calls = response.get("tool_calls", [])
            if not tool_calls:
                # No tool calls — we have the final response
                return response.get("content", "HEARTBEAT_OK"), tool_calls_made, total_usage

            # Execute tool calls
            for tc in tool_calls:
                tool_name = tc["function"]["name"]
                tool_args = json.loads(tc["function"]["arguments"])

                logger.info(f"[HEARTBEAT] Tool call: {tool_name}")
                tool_calls_made.append({"name": tool_name, "arguments": tool_args})

                try:
                    result = await execute_tool(
                        tool_name=tool_name,
                        arguments=tool_args,
                        user_id=HEARTBEAT_USER_ID,
                    )
                except Exception as e:
                    result = json.dumps({"error": str(e)})

                # Append assistant tool call + tool result to messages
                messages.append({
                    "role": "assistant",
                    "tool_calls": [tc],
                })
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result if isinstance(result, str) else json.dumps(result),
                })

        # Hit max iterations
        logger.warning(f"[HEARTBEAT] Hit max iterations ({max_iterations})")
        return "HEARTBEAT_OK", tool_calls_made, total_usage

    def _load_system_prompt(self) -> str:
        """Load the coordinator system prompt."""
        prompt_path = Path("prompts/coordinator.txt")
        if prompt_path.exists():
            return prompt_path.read_text()
        return "You are Margot, a proactive AI assistant."

    # ── State Logging ─────────────────────────────────────────

    async def _log_state(
        self,
        scheduled_time: str,
        response_type: str,
        response_summary: str = "",
        tools_used: list | None = None,
        duration_ms: int = 0,
        notifications_sent: int = 0,
        token_usage: dict | None = None,
    ):
        """Log heartbeat execution state to PostgreSQL."""
        async with get_db_session() as db:
            await db.execute(
                text("""
                    INSERT INTO heartbeat_state
                        (scheduled_time, response_type, response_summary,
                         tools_used, duration_ms, notifications_sent, token_usage)
                    VALUES
                        (:scheduled_time, :response_type, :response_summary,
                         :tools_used::jsonb, :duration_ms, :notifications_sent, :token_usage::jsonb)
                """),
                {
                    "scheduled_time": scheduled_time,
                    "response_type": response_type,
                    "response_summary": response_summary,
                    "tools_used": json.dumps(tools_used or []),
                    "duration_ms": duration_ms,
                    "notifications_sent": notifications_sent,
                    "token_usage": json.dumps(token_usage or {}),
                },
            )
            await db.commit()


# ── Singleton ─────────────────────────────────────────────────

_heartbeat_service: HeartbeatService | None = None


def get_heartbeat_service() -> HeartbeatService:
    global _heartbeat_service
    if _heartbeat_service is None:
        _heartbeat_service = HeartbeatService()
    return _heartbeat_service
```

---

## Integration Points

### 1. Start/Stop in main.py lifespan

**File**: `margot-backend/app/main.py`

Add heartbeat startup after MCP initialization (before `yield`) and shutdown after MCP cleanup:

```python
# ── In the lifespan function, BEFORE yield ──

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

# ── yield ──

# ── After yield (shutdown), BEFORE MCP cleanup ──

# Stop Heartbeat Service
try:
    from app.services.heartbeat_service import get_heartbeat_service

    heartbeat = get_heartbeat_service()
    await heartbeat.stop()
    logger.info("[HEARTBEAT] Heartbeat service stopped")
except Exception as e:
    logger.warning(f"[HEARTBEAT] Cleanup error: {e}")
```

### 2. Active Conversation Tracking in chat.py

**File**: `margot-backend/app/routers/chat.py`

At the top of the chat endpoint handler (where the user message is received), call `record_activity()`:

```python
# Near the top of the chat endpoint, after extracting user_id
from app.services.heartbeat_service import get_heartbeat_service

heartbeat = get_heartbeat_service()
heartbeat.record_activity()
```

This is lightweight (sets a single timestamp) and tells the heartbeat service that Patrick is actively chatting.

### 3. Admin Endpoint for Heartbeat Status

**File**: `margot-backend/app/routers/admin.py`

Add an endpoint to view recent heartbeat history:

```python
@router.get("/heartbeat/status")
async def get_heartbeat_status():
    """Get recent heartbeat execution history."""
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT scheduled_time, executed_at, response_type,
                       response_summary, duration_ms, notifications_sent,
                       token_usage, created_date
                FROM heartbeat_state
                ORDER BY executed_at DESC
                LIMIT 20
            """)
        )
        rows = result.fetchall()

    return {
        "heartbeats": [
            {
                "scheduled_time": row.scheduled_time,
                "executed_at": row.executed_at.isoformat(),
                "response_type": row.response_type,
                "response_summary": row.response_summary,
                "duration_ms": row.duration_ms,
                "notifications_sent": row.notifications_sent,
                "token_usage": row.token_usage,
                "date": row.created_date.isoformat(),
            }
            for row in rows
        ]
    }
```

---

## Testing

### 1. Run Migration

```bash
psql -U margot -d margot_db -f margot-backend/migrations/add_heartbeat_state.sql
```

### 2. Test HEARTBEAT.md Loading

```bash
# Verify the file exists and is readable
cat margot-backend/prompts/HEARTBEAT.md
```

### 3. Manual Heartbeat Trigger

For testing, temporarily add a test endpoint or modify the schedule tolerance:

```python
# Quick test: add to admin.py temporarily
@router.post("/heartbeat/trigger")
async def trigger_heartbeat():
    """Manually trigger a heartbeat for testing."""
    from app.services.heartbeat_service import get_heartbeat_service
    heartbeat = get_heartbeat_service()
    await heartbeat._execute_heartbeat("manual")
    return {"status": "triggered"}
```

```bash
# Trigger manually
curl -X POST http://localhost:8000/api/admin/heartbeat/trigger

# Check state
curl http://localhost:8000/api/admin/heartbeat/status
```

### 4. Verify Active Conversation Skip

```bash
# 1. Send a chat message (sets last_message_at)
# 2. Immediately trigger heartbeat
# 3. Verify it logs "skipped_active" in heartbeat_state
```

### 5. Verify Notification Delivery

```bash
# 1. Edit HEARTBEAT.md to include something that will definitely trigger
#    e.g., "Always send a test notification saying hello"
# 2. Trigger heartbeat
# 3. Check notification_queue table for the notification
psql -U margot -d margot_db -c "SELECT title, body, status FROM notification_queue ORDER BY created_at DESC LIMIT 5;"
```

---

## Success Criteria

- [ ] Migration runs cleanly on existing PostgreSQL
- [ ] HEARTBEAT.md is read fresh from disk on each execution
- [ ] Heartbeat fires at 9am, 12pm, 5pm, 9pm (within ±2 min tolerance)
- [ ] Heartbeat skips during quiet hours (midnight–9am)
- [ ] Heartbeat skips when Patrick is in an active conversation (last message <10 min ago)
- [ ] Each slot only fires once per day (no duplicate executions)
- [ ] Coordinator receives full tool set and can call tools during heartbeat
- [ ] `send_notification` tool works from heartbeat context
- [ ] All executions logged to `heartbeat_state` table with timing and token usage
- [ ] Admin endpoint returns recent heartbeat history
- [ ] Manual trigger endpoint works for testing
- [ ] Heartbeat starts/stops cleanly with backend lifecycle
- [ ] Editing HEARTBEAT.md changes behavior without restart

---

## Rollback

- Remove heartbeat start/stop from `main.py`
- Remove `record_activity()` call from `chat.py`
- Remove admin endpoints from `admin.py`
- Delete `app/services/heartbeat_service.py`
- Delete `prompts/HEARTBEAT.md`
- Drop table: `DROP TABLE IF EXISTS heartbeat_state CASCADE;`
- Delete migration file
