"""Proactive heartbeat service — scheduled background checks with iOS push notifications."""

import asyncio
import hashlib
import json
import logging
import re
import statistics
import time
import uuid
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.config import settings
from app.database import get_db_session

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

HEARTBEAT_SCHEDULE = ["09:00", "12:00", "17:00", "21:00"]
QUIET_START = 0  # midnight
QUIET_END = 9  # 9 AM ET
ACTIVE_CONVERSATION_MINUTES = 10
BOOT_GRACE_MINUTES = 2
SCHEDULE_TOLERANCE_MINUTES = 5
HEARTBEAT_TIMEOUT_SECONDS = 90
MAX_NOTIFICATIONS_PER_HEARTBEAT = 5
MAX_HEARTBEAT_ITERATIONS = 15

ET = ZoneInfo("America/New_York")

HEARTBEAT_ALLOWED_TOOLS = {
    "search_web",
    "gcloud_gmail_search_messages",
    "gcloud_calendar_list_events",
    "gcloud_run_ga4_report",
    "gcloud_search_console_query",
    "github_list_pull_requests",
    "send_notification",
}


# ─────────────────────────────────────────────────────────────────────────────
# In-memory metrics (reset on restart)
# ─────────────────────────────────────────────────────────────────────────────


class HeartbeatMetrics:
    """Lightweight in-memory counters for heartbeat operations.

    Note: process-local only — not accurate across multiple workers/instances.
    Counters reset on restart. For cross-instance metrics, use DB-derived health queries.
    """

    def __init__(self):
        self.executed_total: int = 0
        self.error_total: int = 0
        self.timeout_total: int = 0
        self.watch_trigger_total: int = 0
        self.notification_sent_total: int = 0
        self.durations: deque = deque(maxlen=100)

    def record(
        self,
        status: str,
        duration_ms: int,
        notifications_sent: int = 0,
        watch_triggers: int = 0,
    ):
        """Record a completed heartbeat execution."""
        if status.startswith("skipped_"):
            return
        self.executed_total += 1
        self.durations.append(duration_ms)
        self.notification_sent_total += notifications_sent
        self.watch_trigger_total += watch_triggers
        if status == "error":
            self.error_total += 1
        elif status == "timeout":
            self.timeout_total += 1

    def snapshot(self) -> dict:
        durations = list(self.durations)
        return {
            "executed_total": self.executed_total,
            "error_total": self.error_total,
            "timeout_total": self.timeout_total,
            "watch_trigger_total": self.watch_trigger_total,
            "notification_sent_total": self.notification_sent_total,
            "avg_duration_ms": int(statistics.mean(durations)) if durations else 0,
            "p95_duration_ms": int(statistics.quantiles(durations, n=20)[-1])
            if len(durations) >= 2
            else (durations[0] if durations else 0),
        }


_heartbeat_metrics: Optional[HeartbeatMetrics] = None


def get_heartbeat_metrics() -> HeartbeatMetrics:
    global _heartbeat_metrics
    if _heartbeat_metrics is None:
        _heartbeat_metrics = HeartbeatMetrics()
    return _heartbeat_metrics


HEARTBEAT_SYSTEM_PROMPT = (
    "You are Margot's heartbeat service running a scheduled background check. "
    "You have a LIMITED set of tools — only use the ones provided. "
    "Follow the checklist exactly. For each item, call the appropriate tool, "
    "evaluate the result, and decide whether Patrick needs to be notified.\n\n"
    "IMPORTANT:\n"
    "- If NOTHING needs attention, respond with exactly HEARTBEAT_OK (nothing else).\n"
    "- If something needs attention, use send_notification to alert Patrick, "
    "then provide a brief summary of what you found.\n"
    "- Do NOT fabricate data. If a tool fails, skip that check and move on.\n"
    "- Keep notifications concise: 1-5 word titles, 1-3 sentence bodies.\n"
)

PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"
HEARTBEAT_CHECKLIST_FILE = PROMPTS_DIR / "HEARTBEAT.md"


# ─────────────────────────────────────────────────────────────────────────────
# Tool-call normalizer
# ─────────────────────────────────────────────────────────────────────────────


def _extract_tool_call_fields(tc) -> tuple:
    """Extract (id, name, arguments_json) from object or dict tool call.

    Returns ("unknown", "", "{}") on malformed payloads so the caller can
    safely reject the tool call via the allowlist check instead of crashing
    the entire ReAct loop.
    """
    try:
        if hasattr(tc, "function"):
            return tc.id, tc.function.name, tc.function.arguments
        return tc["id"], tc["function"]["name"], tc["function"]["arguments"]
    except (KeyError, TypeError, AttributeError) as e:
        logger.warning("[HEARTBEAT] Malformed tool call payload (%s): %r", e, tc)
        return ("unknown", "", "{}")


# ─────────────────────────────────────────────────────────────────────────────
# Sanitization
# ─────────────────────────────────────────────────────────────────────────────

_EMAIL_RE = re.compile(r"\S+@\S+\.\S+")
_PHONE_RE = re.compile(r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b")
_INTL_PHONE_RE = re.compile(r"\+\d{1,3}\s?\d+")
_CALENDAR_TITLE_RE = re.compile(r'"(title|summary|description)"\s*:\s*"[^"]+"')
_LONG_TOKEN_RE = re.compile(r"\S{200,}")


def _sanitize_log_text(text: Optional[str], max_len: int = 1000) -> Optional[str]:
    """Redact PII and truncate before persisting to heartbeat_log."""
    if not text:
        return text
    text = _EMAIL_RE.sub("[redacted-email]", text)
    text = _PHONE_RE.sub("[redacted-phone]", text)
    text = _INTL_PHONE_RE.sub("[redacted-phone]", text)
    text = _CALENDAR_TITLE_RE.sub(lambda m: f'"{m.group(1)}": "[redacted]"', text)
    text = _LONG_TOKEN_RE.sub("[truncated]", text)
    return text[:max_len]


# ─────────────────────────────────────────────────────────────────────────────
# HeartbeatService
# ─────────────────────────────────────────────────────────────────────────────


class HeartbeatService:
    """Scheduled heartbeat that checks standing instructions and pushes iOS notifications."""

    def __init__(self):
        self._task: Optional[asyncio.Task] = None
        self._boot_time: Optional[datetime] = None
        self._instance_id: str = str(uuid.uuid4())[:12]
        self._running = False

    # ── lifecycle ────────────────────────────────────────────────────────

    async def start(self):
        self._boot_time = datetime.now(ET)
        self._running = True
        self._task = asyncio.create_task(self._scheduler_loop())
        logger.info(
            "[HEARTBEAT] Service started (instance=%s, schedule=%s)",
            self._instance_id,
            HEARTBEAT_SCHEDULE,
        )

    async def stop(self):
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("[HEARTBEAT] Service stopped (instance=%s)", self._instance_id)

    # ── scheduler loop ──────────────────────────────────────────────────

    async def _scheduler_loop(self):
        """Tick every 60 s, check if a scheduled slot is due."""
        sweep_counter = 0
        while self._running:
            try:
                await self._check_and_execute()
                # LOBSTER-07: run interval/cron watches every tick
                if settings.heartbeat_interval_watches_enabled:
                    asyncio.create_task(self._run_interval_watches())
                sweep_counter += 1
                if sweep_counter >= 5:  # sweep stale claims every ~5 min
                    await self._sweep_stale_claims()
                    sweep_counter = 0
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("[HEARTBEAT] Scheduler tick error")
            await asyncio.sleep(60)

    async def _check_and_execute(self):
        """If the current time is within tolerance of a scheduled slot, execute."""
        now = datetime.now(ET)
        for scheduled_time in HEARTBEAT_SCHEDULE:
            if self._is_within_tolerance(now, scheduled_time):
                await self._execute_heartbeat(now.date(), scheduled_time, now)
                return  # only one slot per tick

    @staticmethod
    def _is_within_tolerance(now: datetime, scheduled_time: str) -> bool:
        hour, minute = map(int, scheduled_time.split(":"))
        scheduled_dt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)

        # Only allow triggering on/after the slot time.
        # Using absolute delta causes pre-slot claims (e.g. 08:55 claiming 09:00)
        # which then get finalized as skipped_quiet and prevent the real 09:00 run.
        if now < scheduled_dt:
            return False

        delta = (now - scheduled_dt).total_seconds()
        return delta <= SCHEDULE_TOLERANCE_MINUTES * 60

    # ── claim-first execution pipeline ──────────────────────────────────

    async def _execute_heartbeat(self, date_et, scheduled_time: str, now: datetime):
        """Claim slot first, then run skip checks and coordinator."""
        start_ts = time.monotonic()
        correlation_id = str(uuid.uuid4())

        # 1. Claim slot via INSERT … ON CONFLICT DO NOTHING
        slot_id = await self._claim_slot(date_et, scheduled_time, correlation_id)
        if slot_id is None:
            return  # another instance owns this slot

        logger.info(
            "[HEARTBEAT] Claimed slot %s/%s (id=%s, corr=%s)",
            date_et,
            scheduled_time,
            slot_id,
            correlation_id[:8],
        )

        # 2. Skip checks (finalize claimed row with skip status)
        # Use current ET hour, not slot hour — prevents pre-9:00 execution
        # (e.g. 08:56 within tolerance of 09:00 slot)
        current_hour = now.hour
        if QUIET_START <= current_hour < QUIET_END:
            await self._finalize_slot(
                slot_id, "skipped_quiet", start_ts, skip_reason="Quiet hours"
            )
            return

        if (
            self._boot_time
            and (now - self._boot_time).total_seconds() < BOOT_GRACE_MINUTES * 60
        ):
            await self._finalize_slot(
                slot_id, "skipped_boot", start_ts, skip_reason="Boot grace period"
            )
            return

        if await self._is_active_conversation():
            await self._finalize_slot(
                slot_id, "skipped_active", start_ts, skip_reason="Active conversation"
            )
            return

        # 3. Load checklist
        checklist = self._load_checklist()
        if checklist is None:
            await self._finalize_slot(
                slot_id, "error", start_ts, error_message="HEARTBEAT.md not found"
            )
            return

        checklist_hash = hashlib.sha256(checklist.encode()).hexdigest()[:16]

        # 4. Mark started
        await self._mark_started(slot_id)

        # 5. Run coordinator
        try:
            response_text, tool_count, notif_count, _tool_log = await asyncio.wait_for(
                self._run_coordinator(checklist, now),
                timeout=HEARTBEAT_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            await self._finalize_slot(
                slot_id,
                "timeout",
                start_ts,
                error_message="Coordinator timed out",
                checklist_hash=checklist_hash,
            )
            return
        except Exception as e:
            await self._finalize_slot(
                slot_id,
                "error",
                start_ts,
                error_message=str(e),
                checklist_hash=checklist_hash,
            )
            return

        # 6. Determine status
        status = "ok" if response_text.strip() == "HEARTBEAT_OK" else "notified"

        await self._finalize_slot(
            slot_id,
            status,
            start_ts,
            response_summary=response_text,
            notifications_sent=notif_count,
            tool_calls_made=tool_count,
            checklist_hash=checklist_hash,
        )
        logger.info(
            "[HEARTBEAT] Completed %s/%s → %s (tools=%d, notifs=%d, %dms)",
            date_et,
            scheduled_time,
            status,
            tool_count,
            notif_count,
            int((time.monotonic() - start_ts) * 1000),
        )

        # 7. Optional watch layer (disabled by default)
        # Heartbeat's primary contract is checklist-only execution from HEARTBEAT.md.
        # Watches are an opt-in extension behind heartbeat_interval_watches_enabled.
        if settings.heartbeat_interval_watches_enabled:
            await self._run_watches(date_et, scheduled_time)

    # ── DB helpers ──────────────────────────────────────────────────────

    async def _claim_slot(
        self, date_et, scheduled_time: str, correlation_id: str
    ) -> Optional[str]:
        """INSERT … ON CONFLICT DO NOTHING RETURNING id — returns None if already claimed."""
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    INSERT INTO heartbeat_log
                        (scheduled_date_et, scheduled_time, status, instance_id, correlation_id)
                    VALUES
                        (:date_et, :time, 'running', :instance_id, CAST(:corr_id AS uuid))
                    ON CONFLICT (scheduled_date_et, scheduled_time) DO NOTHING
                    RETURNING CAST(id AS text)
                """),
                {
                    "date_et": date_et,
                    "time": scheduled_time,
                    "instance_id": self._instance_id,
                    "corr_id": correlation_id,
                },
            )
            row = result.fetchone()
            return row[0] if row else None

    async def _mark_started(self, slot_id: str):
        async with get_db_session() as db:
            await db.execute(
                text(
                    "UPDATE heartbeat_log SET started_at = NOW() WHERE id = CAST(:id AS uuid)"
                ),
                {"id": slot_id},
            )

    async def _finalize_slot(
        self,
        slot_id: str,
        status: str,
        start_ts: float,
        *,
        skip_reason: Optional[str] = None,
        response_summary: Optional[str] = None,
        notifications_sent: int = 0,
        tool_calls_made: int = 0,
        checklist_hash: Optional[str] = None,
        error_message: Optional[str] = None,
    ):
        duration_ms = int((time.monotonic() - start_ts) * 1000)
        async with get_db_session() as db:
            await db.execute(
                text("""
                    UPDATE heartbeat_log SET
                        status = :status,
                        executed_at = NOW(),
                        skip_reason = :skip_reason,
                        response_summary = :response_summary,
                        notifications_sent = :notifications_sent,
                        tool_calls_made = :tool_calls_made,
                        checklist_hash = :checklist_hash,
                        error_message = :error_message,
                        duration_ms = :duration_ms
                    WHERE id = CAST(:id AS uuid)
                """),
                {
                    "id": slot_id,
                    "status": status,
                    "skip_reason": skip_reason,
                    "response_summary": _sanitize_log_text(response_summary),
                    "notifications_sent": notifications_sent,
                    "tool_calls_made": tool_calls_made,
                    "checklist_hash": checklist_hash,
                    "error_message": _sanitize_log_text(error_message),
                    "duration_ms": duration_ms,
                },
            )
        logger.info(
            "[HEARTBEAT] Finalized slot %s → %s (%dms)",
            slot_id[:8],
            status,
            duration_ms,
        )

        # Record metrics
        get_heartbeat_metrics().record(
            status=status,
            duration_ms=duration_ms,
            notifications_sent=notifications_sent,
        )

    async def _sweep_stale_claims(self):
        """Recover slots stuck in 'running' past timeout + buffer."""
        stale_threshold = HEARTBEAT_TIMEOUT_SECONDS + 120
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    UPDATE heartbeat_log
                    SET status = 'timeout',
                        error_message = 'Stale running claim recovered by sweeper',
                        executed_at = NOW()
                    WHERE status = 'running'
                      AND COALESCE(started_at, claimed_at) < NOW() - make_interval(secs => :threshold)
                    RETURNING CAST(id AS text)
                """),
                {"threshold": stale_threshold},
            )
            rows = result.fetchall()
            if rows:
                logger.warning(
                    "[HEARTBEAT] Swept %d stale claims: %s",
                    len(rows),
                    [r[0][:8] for r in rows],
                )

    # ── active conversation check ───────────────────────────────────────

    async def _is_active_conversation(self) -> bool:
        """True if last USER message is within ACTIVE_CONVERSATION_MINUTES."""
        user_id = settings.heartbeat_user_id
        cutoff = datetime.utcnow() - timedelta(minutes=ACTIVE_CONVERSATION_MINUTES)
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT 1 FROM messages m
                    JOIN conversations c ON c.id = m.conversation_id
                    WHERE c.user_id = :user_id
                      AND m.role = 'user'
                      AND m.created_at > :cutoff
                    LIMIT 1
                """),
                {"user_id": user_id, "cutoff": cutoff},
            )
            return result.fetchone() is not None

    # ── checklist loader ────────────────────────────────────────────────

    @staticmethod
    def _load_checklist() -> Optional[str]:
        try:
            return HEARTBEAT_CHECKLIST_FILE.read_text(encoding="utf-8")
        except FileNotFoundError:
            logger.error(
                "[HEARTBEAT] HEARTBEAT.md not found at %s", HEARTBEAT_CHECKLIST_FILE
            )
            return None

    # ── coordinator ReAct loop ──────────────────────────────────────────

    async def _run_coordinator(
        self,
        checklist: str,
        now: datetime,
        *,
        block_notifications: bool = False,
    ) -> tuple[str, int, int, list]:
        """
        Non-streaming ReAct loop using existing LLM and tool infrastructure.

        Returns (response_text, tool_call_count, notification_count, tool_log).
        """
        from app.services.llm_service import get_llm_service
        from app.routers.chat import (
            _TOOLS_CACHE,
            initialize_tools_cache,
            execute_tool_call,
            prepare_skills_for_request,
            ChatRequestContext,
            handle_read_skill,
        )
        from app.mcp.tool_definitions import get_read_skill_tool

        # Ensure tool cache is available
        tools_cache = _TOOLS_CACHE
        if not tools_cache:
            logger.warning("[HEARTBEAT] Tool cache empty, attempting initialization")
            await initialize_tools_cache()
            from app.routers.chat import _TOOLS_CACHE as refreshed_cache

            tools_cache = refreshed_cache
            if not tools_cache:
                raise RuntimeError("Tool cache unavailable")

        llm = get_llm_service()
        user_id = settings.heartbeat_user_id

        timestamp_str = now.strftime("%Y-%m-%d %H:%M %Z")
        user_prompt = (
            f"Current time: {timestamp_str}\n\n"
            f"Run the following heartbeat checklist:\n\n{checklist}"
        )

        # ── Skills V2 preparation ────────────────────────────────────────
        task_text = f"Heartbeat check at {timestamp_str}: {checklist[:200]}"
        skill_context = ""
        request_context = ChatRequestContext()

        if settings.enable_skills_v2:
            try:
                skill_context, request_context = await prepare_skills_for_request(
                    task=task_text,
                    user_id=user_id,
                )
                inject_count = (
                    len(request_context.partitioned_skills.inject)
                    if request_context.partitioned_skills
                    else 0
                )
                avail_count = (
                    len(request_context.partitioned_skills.available)
                    if request_context.partitioned_skills
                    else 0
                )
                logger.info(
                    "[HEARTBEAT][SKILLS] prepared inject=%d available=%d",
                    inject_count,
                    avail_count,
                )
            except Exception:
                logger.exception(
                    "[HEARTBEAT][SKILLS] preparation failed, continuing without skills"
                )
                skill_context = ""
                request_context = ChatRequestContext()

        # ── Build per-run effective allowlist ─────────────────────────────
        effective_allowed = set(HEARTBEAT_ALLOWED_TOOLS)

        if settings.enable_skills_v2:
            effective_allowed.add("read_skill")

            # Narrow from injected skills' allowed_tools (intersection)
            if (
                request_context.partitioned_skills
                and request_context.partitioned_skills.inject
            ):
                inject_tool_hints: set = set()
                for skill in request_context.partitioned_skills.inject:
                    if skill.allowed_tools:
                        inject_tool_hints.update(skill.allowed_tools)
                if inject_tool_hints:
                    # Intersect but always keep infrastructure tools
                    infrastructure = {"read_skill", "send_notification"}
                    effective_allowed = (
                        effective_allowed & inject_tool_hints
                    ) | infrastructure

        # Filter tools cache to effective allowlist
        filtered_tools = [
            t
            for t in tools_cache
            if t.get("function", {}).get("name") in effective_allowed
        ]

        # Ensure read_skill definition is present when Skills V2 is on
        if settings.enable_skills_v2:
            has_read_skill = any(
                t.get("function", {}).get("name") == "read_skill"
                for t in filtered_tools
            )
            if not has_read_skill:
                filtered_tools.append(get_read_skill_tool())

        if not filtered_tools:
            raise RuntimeError("No heartbeat-allowed tools found in cache")

        # ── Build messages with optional skill context ───────────────────
        messages = [{"role": "system", "content": HEARTBEAT_SYSTEM_PROMPT}]
        if skill_context:
            messages.append({"role": "system", "content": skill_context})
        messages.append({"role": "user", "content": user_prompt})

        tool_count = 0
        notif_count = 0
        last_content = ""
        tool_log: list[dict] = []

        for iteration in range(MAX_HEARTBEAT_ITERATIONS):
            result = await llm.get_completion(
                messages=messages,
                tools=filtered_tools,
                tool_choice="auto",
            )

            content = result.get("content") or ""
            tool_calls = result.get("tool_calls")

            if not tool_calls:
                last_content = content
                break

            # Build assistant message with tool calls
            assistant_msg = {"role": "assistant", "content": content, "tool_calls": []}
            for tc in tool_calls:
                tc_id, tc_name, tc_args_json = _extract_tool_call_fields(tc)
                assistant_msg["tool_calls"].append(
                    {
                        "id": tc_id,
                        "type": "function",
                        "function": {
                            "name": tc_name,
                            "arguments": tc_args_json,
                        },
                    }
                )
            messages.append(assistant_msg)

            # Execute each tool call
            for tc in tool_calls:
                tc_id, fn_name, tc_args_json = _extract_tool_call_fields(tc)
                try:
                    args = json.loads(tc_args_json)
                except (json.JSONDecodeError, TypeError):
                    args = {}

                # Allowlist enforcement
                if fn_name not in effective_allowed:
                    tool_result_content = json.dumps(
                        {
                            "success": False,
                            "content": f"Tool '{fn_name}' is not allowed in heartbeat context.",
                        }
                    )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc_id,
                            "content": tool_result_content,
                        }
                    )
                    continue

                # Notification blocking (dry-run mode)
                if fn_name == "send_notification" and block_notifications:
                    tool_result_content = json.dumps(
                        {
                            "success": True,
                            "content": "[DRY-RUN] Notification suppressed — would have sent",
                            "dry_run": True,
                        }
                    )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc_id,
                            "content": tool_result_content,
                        }
                    )
                    notif_count += 1
                    tool_log.append({"name": fn_name, "success": True, "blocked": True})
                    continue

                # Notification cap
                if fn_name == "send_notification":
                    if notif_count >= MAX_NOTIFICATIONS_PER_HEARTBEAT:
                        tool_result_content = json.dumps(
                            {
                                "success": False,
                                "content": f"Notification cap reached ({MAX_NOTIFICATIONS_PER_HEARTBEAT}). No more notifications allowed this heartbeat.",
                            }
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tc_id,
                                "content": tool_result_content,
                            }
                        )
                        continue

                # ── read_skill interception ───────────────────────────
                if fn_name == "read_skill":
                    skill_name = args.get("skill_name") or args.get("name", "")
                    try:
                        tool_result = await handle_read_skill(
                            skill_name, request_context
                        )
                        tool_count += 1
                        tool_log.append(
                            {
                                "name": fn_name,
                                "success": tool_result.get("success", False),
                                "blocked": False,
                            }
                        )
                        if tool_result.get("success"):
                            logger.info(
                                "[HEARTBEAT][SKILLS] read_skill loaded=%s", skill_name
                            )
                        else:
                            logger.info(
                                "[HEARTBEAT][SKILLS] read_skill denied=%s", skill_name
                            )
                    except Exception as e:
                        logger.error("[HEARTBEAT][SKILLS] read_skill failed: %s", e)
                        tool_result = {"success": False, "content": f"Error: {e}"}
                        tool_count += 1
                        tool_log.append(
                            {"name": fn_name, "success": False, "blocked": False}
                        )
                else:
                    # ── Standard tool execution ──────────────────────
                    try:
                        tool_result = await execute_tool_call(
                            function_name=fn_name,
                            arguments=args,
                            user_query="[heartbeat]",
                            user_id=user_id,
                            source="heartbeat",
                        )
                        tool_count += 1
                        success = (
                            tool_result.get("success", False)
                            if isinstance(tool_result, dict)
                            else True
                        )
                        tool_log.append(
                            {"name": fn_name, "success": success, "blocked": False}
                        )
                        if fn_name == "send_notification" and tool_result.get(
                            "success"
                        ):
                            notif_count += 1
                    except Exception as e:
                        logger.error("[HEARTBEAT] Tool %s failed: %s", fn_name, e)
                        tool_result = {"success": False, "content": f"Error: {e}"}
                        tool_count += 1
                        tool_log.append(
                            {"name": fn_name, "success": False, "blocked": False}
                        )

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "content": json.dumps(tool_result)
                        if isinstance(tool_result, dict)
                        else str(tool_result),
                    }
                )

            last_content = content
        else:
            # Hit MAX_HEARTBEAT_ITERATIONS
            logger.warning(
                "[HEARTBEAT] Hit max iterations (%d)", MAX_HEARTBEAT_ITERATIONS
            )

        return (last_content, tool_count, notif_count, tool_log)

    # ── dry-run execution ────────────────────────────────────────────────

    async def execute_dry_run(self, config: dict) -> dict:
        """Run a dry heartbeat — same skip-check + coordinator path, no DB writes.

        Args:
            config: Dict with optional keys: simulate_time_et, slot, watch_ids,
                    allow_notifications, force_notifications.

        Returns:
            Structured result dict with dry_run=True.
        """
        start_ts = time.monotonic()

        # Parse simulated time
        simulate_time_str = config.get("simulate_time_et")
        if simulate_time_str:
            try:
                now = datetime.fromisoformat(simulate_time_str)
                if now.tzinfo is None:
                    now = now.replace(tzinfo=ET)
            except (ValueError, TypeError) as e:
                return {
                    "dry_run": True,
                    "error": f"Invalid simulate_time_et: {e}",
                    "status": "error",
                }
        else:
            now = datetime.now(ET)

        # Determine slot
        slot = config.get("slot")
        if not slot:
            slot = now.strftime("%H:%M")

        allow_notifications = config.get("allow_notifications", False)
        watch_ids = config.get("watch_ids")

        # Skip checks (same logic as _execute_heartbeat, but no DB writes)
        current_hour = now.hour
        if QUIET_START <= current_hour < QUIET_END:
            return {
                "dry_run": True,
                "simulated_time": now.isoformat(),
                "slot": slot,
                "watch_ids": watch_ids,
                "allow_notifications": allow_notifications,
                "skipped": True,
                "skip_reason": "Quiet hours",
                "status": "skipped_quiet",
                "duration_ms": int((time.monotonic() - start_ts) * 1000),
                "error": None,
            }

        if (
            self._boot_time
            and (now - self._boot_time).total_seconds() < BOOT_GRACE_MINUTES * 60
        ):
            return {
                "dry_run": True,
                "simulated_time": now.isoformat(),
                "slot": slot,
                "watch_ids": watch_ids,
                "allow_notifications": allow_notifications,
                "skipped": True,
                "skip_reason": "Boot grace period",
                "status": "skipped_boot",
                "duration_ms": int((time.monotonic() - start_ts) * 1000),
                "error": None,
            }

        if await self._is_active_conversation():
            return {
                "dry_run": True,
                "simulated_time": now.isoformat(),
                "slot": slot,
                "watch_ids": watch_ids,
                "allow_notifications": allow_notifications,
                "skipped": True,
                "skip_reason": "Active conversation",
                "status": "skipped_active",
                "duration_ms": int((time.monotonic() - start_ts) * 1000),
                "error": None,
            }

        # Load checklist
        checklist = self._load_checklist()
        if checklist is None:
            return {
                "dry_run": True,
                "simulated_time": now.isoformat(),
                "slot": slot,
                "watch_ids": watch_ids,
                "allow_notifications": allow_notifications,
                "skipped": False,
                "skip_reason": None,
                "status": "error",
                "error": "HEARTBEAT.md not found",
                "duration_ms": int((time.monotonic() - start_ts) * 1000),
            }

        checklist_hash = hashlib.sha256(checklist.encode()).hexdigest()[:16]

        # Run coordinator (same path as live, with optional notification blocking)
        block_notifications = not allow_notifications
        try:
            response_text, tool_count, notif_count, tool_log = await asyncio.wait_for(
                self._run_coordinator(
                    checklist, now, block_notifications=block_notifications
                ),
                timeout=HEARTBEAT_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            return {
                "dry_run": True,
                "simulated_time": now.isoformat(),
                "slot": slot,
                "watch_ids": watch_ids,
                "allow_notifications": allow_notifications,
                "skipped": False,
                "skip_reason": None,
                "checklist_hash": checklist_hash,
                "status": "timeout",
                "error": "Coordinator timed out",
                "duration_ms": int((time.monotonic() - start_ts) * 1000),
            }
        except Exception as e:
            return {
                "dry_run": True,
                "simulated_time": now.isoformat(),
                "slot": slot,
                "watch_ids": watch_ids,
                "allow_notifications": allow_notifications,
                "skipped": False,
                "skip_reason": None,
                "checklist_hash": checklist_hash,
                "status": "error",
                "error": str(e),
                "duration_ms": int((time.monotonic() - start_ts) * 1000),
            }

        status = "ok" if response_text.strip() == "HEARTBEAT_OK" else "notified"
        notifications_blocked = sum(1 for t in tool_log if t.get("blocked"))
        duration_ms = int((time.monotonic() - start_ts) * 1000)

        return {
            "dry_run": True,
            "simulated_time": now.isoformat(),
            "slot": slot,
            "watch_ids": watch_ids,
            "allow_notifications": allow_notifications,
            "skipped": False,
            "skip_reason": None,
            "checklist_hash": checklist_hash,
            "coordinator_response": response_text.strip(),
            "status": status,
            "tool_calls_made": tool_count,
            "notifications_attempted": notif_count,
            "notifications_sent": notif_count if allow_notifications else 0,
            "notifications_blocked": notifications_blocked,
            "duration_ms": duration_ms,
            "tools_executed": tool_log,
            "error": None,
        }

    # ── watch execution ────────────────────────────────────────────────

    async def _run_watches(self, date_et, scheduled_time: str):
        """Execute all enabled watches for this slot."""
        try:
            from app.services.watch_registry import run_watches_for_slot

            user_id = settings.heartbeat_user_id
            summary = await run_watches_for_slot(scheduled_time, date_et, user_id)
            if summary["evaluated"] > 0:
                logger.info(
                    "[HEARTBEAT] Watches: %d evaluated, %d triggered, %d errors",
                    summary["evaluated"],
                    summary["triggered"],
                    summary["errors"],
                )
                if summary["triggered"] > 0:
                    get_heartbeat_metrics().watch_trigger_total += summary["triggered"]
        except Exception:
            logger.exception("[HEARTBEAT] Watch execution failed (non-fatal)")

    async def _run_interval_watches(self):
        """Execute due interval/cron watches (LOBSTER-07). Fire-and-forget."""
        try:
            from app.services.watch_registry import run_interval_watches

            user_id = settings.heartbeat_user_id
            count = await run_interval_watches(user_id, tool_caller=None)
            if count > 0:
                logger.info("[HEARTBEAT] Interval watches evaluated: %d", count)
        except Exception:
            logger.exception("[HEARTBEAT] Interval watch execution failed (non-fatal)")

    # ── public helpers for admin endpoints ──────────────────────────────

    @property
    def running(self) -> bool:
        return self._running

    @property
    def instance_id(self) -> str:
        return self._instance_id


# ─────────────────────────────────────────────────────────────────────────────
# Singleton
# ─────────────────────────────────────────────────────────────────────────────

_heartbeat_service: Optional[HeartbeatService] = None


def get_heartbeat_service() -> HeartbeatService:
    global _heartbeat_service
    if _heartbeat_service is None:
        _heartbeat_service = HeartbeatService()
    return _heartbeat_service
