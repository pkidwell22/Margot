"""Watch registry for heartbeat service (HB-03).

Manages persistent watch definitions, evaluates them at scheduled heartbeat slots,
applies cooldown/hysteresis notification logic, and persists state + audit events.
"""

import asyncio
import logging
import time
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.config import settings
from app.database import get_db_session
from app.services.watch_evaluators import (
    EvalResult,
    get_evaluator,
)

logger = logging.getLogger(__name__)

ET = ZoneInfo("America/New_York")

# Per-watch evaluation timeout (seconds)
WATCH_EVAL_TIMEOUT = 30

# Global slot budget for all watches (seconds)
WATCH_SLOT_BUDGET = 90


# ─────────────────────────────────────────────────────────────────────────────
# CRUD operations
# ─────────────────────────────────────────────────────────────────────────────


async def create_watch(watch_data: Dict[str, Any], user_id: str) -> Dict[str, Any]:
    """Insert a new watch and return it with its generated id."""
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                INSERT INTO heartbeat_watches
                    (user_id, name, watch_type, schedule_slots, target,
                     threshold_numeric, threshold_text, currency, skill_name,
                     cooldown_minutes, hysteresis_pct, prompt_override,
                     schedule_mode, interval_minutes, cron_expression)
                VALUES
                    (:user_id, :name, :watch_type, :schedule_slots, CAST(:target AS jsonb),
                     :threshold_numeric, :threshold_text, :currency, :skill_name,
                     :cooldown_minutes, :hysteresis_pct, :prompt_override,
                     :schedule_mode, :interval_minutes, :cron_expression)
                RETURNING
                    CAST(id AS text), name, enabled, watch_type, schedule_slots,
                    target, threshold_numeric, threshold_text, currency, skill_name,
                    cooldown_minutes, hysteresis_pct, prompt_override,
                    created_at, updated_at,
                    schedule_mode, interval_minutes, cron_expression
            """),
            {
                "user_id": user_id,
                "name": watch_data["name"],
                "watch_type": watch_data["watch_type"],
                "schedule_slots": watch_data.get(
                    "schedule_slots", ["09:00", "12:00", "17:00", "21:00"]
                ),
                "target": _json_dumps(watch_data["target"]),
                "threshold_numeric": _to_decimal(watch_data.get("threshold_numeric")),
                "threshold_text": watch_data.get("threshold_text"),
                "currency": watch_data.get("currency"),
                "skill_name": watch_data.get("skill_name"),
                "cooldown_minutes": watch_data.get("cooldown_minutes", 720),
                "hysteresis_pct": _to_decimal(watch_data.get("hysteresis_pct", 0)),
                "prompt_override": watch_data.get("prompt_override"),
                "schedule_mode": watch_data.get("schedule_mode", "slot"),
                "interval_minutes": watch_data.get("interval_minutes"),
                "cron_expression": watch_data.get("cron_expression"),
            },
        )
        row = result.fetchone()
        return _row_to_watch_dict(row)


async def list_watches(user_id: str) -> List[Dict[str, Any]]:
    """List all watches for a user with joined state."""
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT
                    CAST(w.id AS text), w.name, w.enabled, w.watch_type,
                    w.schedule_slots, w.target, w.threshold_numeric,
                    w.threshold_text, w.currency, w.skill_name,
                    w.cooldown_minutes, w.hysteresis_pct, w.prompt_override,
                    w.created_at, w.updated_at,
                    w.schedule_mode, w.interval_minutes, w.cron_expression,
                    s.last_status, s.last_observed_numeric, s.last_observed_text,
                    s.last_reason, s.last_evaluated_at, s.last_notified_at,
                    s.consecutive_errors
                FROM heartbeat_watches w
                LEFT JOIN heartbeat_watch_state s ON s.watch_id = w.id
                WHERE w.user_id = :user_id
                ORDER BY w.created_at
            """),
            {"user_id": user_id},
        )
        watches = []
        for row in result.fetchall():
            w = _row_to_watch_dict(row[:18])
            w["state"] = {
                "last_status": row[18],
                "last_observed_numeric": _decimal_to_str(row[19]),
                "last_observed_text": row[20],
                "last_reason": row[21],
                "last_evaluated_at": row[22].isoformat() if row[22] else None,
                "last_notified_at": row[23].isoformat() if row[23] else None,
                "consecutive_errors": row[24] or 0,
            }
            watches.append(w)
        return watches


async def get_watch(watch_id: str, user_id: str) -> Optional[Dict[str, Any]]:
    """Get a single watch by id."""
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT
                    CAST(w.id AS text), w.name, w.enabled, w.watch_type,
                    w.schedule_slots, w.target, w.threshold_numeric,
                    w.threshold_text, w.currency, w.skill_name,
                    w.cooldown_minutes, w.hysteresis_pct, w.prompt_override,
                    w.created_at, w.updated_at,
                    w.schedule_mode, w.interval_minutes, w.cron_expression
                FROM heartbeat_watches w
                WHERE w.id = CAST(:watch_id AS uuid)
                  AND w.user_id = :user_id
            """),
            {"watch_id": watch_id, "user_id": user_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return _row_to_watch_dict(row)


async def update_watch(
    watch_id: str, user_id: str, updates: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """Partial update of a watch. Returns updated watch or None if not found."""
    set_clauses = ["updated_at = NOW()"]
    params: Dict[str, Any] = {"watch_id": watch_id, "user_id": user_id}

    field_map = {
        "name": ("name", lambda v: v),
        "enabled": ("enabled", lambda v: v),
        "watch_type": ("watch_type", lambda v: v),
        "schedule_slots": ("schedule_slots", lambda v: v),
        "target": ("target", lambda v: _json_dumps(v)),
        "threshold_numeric": ("threshold_numeric", lambda v: _to_decimal(v)),
        "threshold_text": ("threshold_text", lambda v: v),
        "currency": ("currency", lambda v: v),
        "skill_name": ("skill_name", lambda v: v),
        "cooldown_minutes": ("cooldown_minutes", lambda v: v),
        "hysteresis_pct": ("hysteresis_pct", lambda v: _to_decimal(v)),
        "prompt_override": ("prompt_override", lambda v: v),
        "schedule_mode": ("schedule_mode", lambda v: v),
        "interval_minutes": ("interval_minutes", lambda v: v),
        "cron_expression": ("cron_expression", lambda v: v),
    }

    type_changed = False
    for key, (col, transform) in field_map.items():
        if key in updates:
            val = updates[key]
            if col == "target":
                set_clauses.append(f"{col} = CAST(:{col} AS jsonb)")
            else:
                set_clauses.append(f"{col} = :{col}")
            params[col] = transform(val)
            if key == "watch_type":
                type_changed = True

    if len(set_clauses) == 1:
        # Nothing to update besides updated_at
        return await get_watch(watch_id, user_id)

    async with get_db_session() as db:
        result = await db.execute(
            text(f"""
                UPDATE heartbeat_watches
                SET {", ".join(set_clauses)}
                WHERE id = CAST(:watch_id AS uuid)
                  AND user_id = :user_id
                RETURNING
                    CAST(id AS text), name, enabled, watch_type, schedule_slots,
                    target, threshold_numeric, threshold_text, currency, skill_name,
                    cooldown_minutes, hysteresis_pct, prompt_override,
                    created_at, updated_at,
                    schedule_mode, interval_minutes, cron_expression
            """),
            params,
        )
        row = result.fetchone()
        if row is None:
            return None

        # Reset state if watch_type changed
        if type_changed:
            await db.execute(
                text(
                    "DELETE FROM heartbeat_watch_state WHERE watch_id = CAST(:wid AS uuid)"
                ),
                {"wid": watch_id},
            )

        return _row_to_watch_dict(row)


async def delete_watch(watch_id: str, user_id: str) -> bool:
    """Delete a watch. Returns True if deleted, False if not found."""
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                DELETE FROM heartbeat_watches
                WHERE id = CAST(:watch_id AS uuid)
                  AND user_id = :user_id
                RETURNING CAST(id AS text)
            """),
            {"watch_id": watch_id, "user_id": user_id},
        )
        return result.fetchone() is not None


# ─────────────────────────────────────────────────────────────────────────────
# Slot execution
# ─────────────────────────────────────────────────────────────────────────────


async def run_watches_for_slot(
    scheduled_time: str, date_et, user_id: str
) -> Dict[str, Any]:
    """Run all enabled watches for a given slot. Called from HeartbeatService.

    Returns summary dict with counts.
    """
    slot_start = time.monotonic()

    # Load enabled watches whose schedule_slots include this time
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT
                    CAST(id AS text), name, watch_type, target,
                    threshold_numeric, threshold_text, currency, skill_name,
                    cooldown_minutes, hysteresis_pct, prompt_override
                FROM heartbeat_watches
                WHERE user_id = :user_id
                  AND enabled = true
                  AND :slot = ANY(schedule_slots)
                ORDER BY created_at
            """),
            {"user_id": user_id, "slot": scheduled_time},
        )
        watches = result.fetchall()

    if not watches:
        return {"evaluated": 0, "triggered": 0, "errors": 0, "skipped": 0}

    summary = {"evaluated": 0, "triggered": 0, "errors": 0, "skipped": 0}

    for watch_row in watches:
        # Check slot budget
        elapsed = time.monotonic() - slot_start
        if elapsed >= WATCH_SLOT_BUDGET:
            # Budget exhausted — record remaining watches as errors
            watch_id = watch_row[0]
            budget_result = EvalResult(
                watch_id=watch_id,
                status="error",
                reason="Slot budget exhausted",
                error_transient=True,
            )
            await _persist_state_and_event(
                watch_id=watch_id,
                result=budget_result,
                date_et=date_et,
                scheduled_time=scheduled_time,
                notified=False,
            )
            summary["errors"] += 1
            logger.warning(
                "[WATCHES] Slot budget exhausted, skipping remaining watches"
            )
            continue

        watch_id = watch_row[0]
        watch_name = watch_row[1]
        watch_type = watch_row[2]
        target = watch_row[3] if isinstance(watch_row[3], dict) else {}
        threshold_numeric = watch_row[4]
        threshold_text = watch_row[5]
        skill_name = watch_row[7]
        cooldown_minutes = watch_row[8]
        hysteresis_pct = watch_row[9] or Decimal("0")
        prompt_override = watch_row[10]

        try:
            result = await _evaluate_single_watch(
                watch_id=watch_id,
                watch_name=watch_name,
                watch_type=watch_type,
                target=target,
                threshold_numeric=threshold_numeric,
                threshold_text=threshold_text,
                skill_name=skill_name,
                cooldown_minutes=cooldown_minutes,
                hysteresis_pct=hysteresis_pct,
                prompt_override=prompt_override,
                date_et=date_et,
                scheduled_time=scheduled_time,
                user_id=user_id,
            )
            summary["evaluated"] += 1
            if result == "triggered":
                summary["triggered"] += 1
            elif result == "error":
                summary["errors"] += 1
            elif result in ("skipped_cooldown", "skipped_acknowledged"):
                summary["skipped"] += 1
        except Exception:
            logger.exception("[WATCHES] Unhandled error evaluating watch %s", watch_id)
            error_result = EvalResult(
                watch_id=watch_id,
                status="error",
                reason="Unhandled exception during evaluation",
                error_transient=True,
            )
            await _persist_state_and_event(
                watch_id=watch_id,
                result=error_result,
                date_et=date_et,
                scheduled_time=scheduled_time,
                notified=False,
            )
            summary["errors"] += 1

    elapsed_ms = int((time.monotonic() - slot_start) * 1000)
    logger.info(
        "[WATCHES] Slot %s/%s complete: %d evaluated, %d triggered, "
        "%d errors, %d skipped (%dms)",
        date_et,
        scheduled_time,
        summary["evaluated"],
        summary["triggered"],
        summary["errors"],
        summary["skipped"],
        elapsed_ms,
    )
    return summary


async def evaluate_watch_dry_run(
    watch_id: str, user_id: str
) -> Optional[Dict[str, Any]]:
    """Run a single watch evaluation without persisting state/events.

    Returns EvalResult fields as dict, or None if watch not found.
    """
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT
                    CAST(id AS text), name, watch_type, target,
                    threshold_numeric, threshold_text, prompt_override
                FROM heartbeat_watches
                WHERE id = CAST(:watch_id AS uuid)
                  AND user_id = :user_id
            """),
            {"watch_id": watch_id, "user_id": user_id},
        )
        row = result.fetchone()
        if row is None:
            return None

    (
        wid,
        name,
        watch_type,
        target,
        threshold_numeric,
        threshold_text,
        prompt_override,
    ) = row
    target = target if isinstance(target, dict) else {}

    evaluator = get_evaluator(watch_type)
    if evaluator is None:
        return {
            "status": "error",
            "reason": f"Unknown watch type: {watch_type}",
        }

    eval_result = await evaluator.evaluate(
        watch_id=wid,
        target=target,
        threshold_numeric=threshold_numeric,
        threshold_text=threshold_text,
        execute_tool=_make_tool_executor(user_id),
        user_id=user_id,
        prompt_override=prompt_override,
    )

    return {
        "status": eval_result.status,
        "observed_numeric": _decimal_to_str(eval_result.observed_numeric),
        "observed_text": eval_result.observed_text,
        "threshold": _decimal_to_str(threshold_numeric),
        "reason": eval_result.reason,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Internal: single watch evaluation + notification decision
# ─────────────────────────────────────────────────────────────────────────────


async def _evaluate_single_watch(
    *,
    watch_id: str,
    watch_name: str,
    watch_type: str,
    target: Dict[str, Any],
    threshold_numeric: Optional[Decimal],
    threshold_text: Optional[str],
    skill_name: Optional[str] = None,
    cooldown_minutes: int,
    hysteresis_pct: Decimal,
    prompt_override: Optional[str],
    date_et,
    scheduled_time: str,
    user_id: str,
    tool_caller=None,
) -> str:
    """Evaluate one watch, apply hysteresis + cooldown, notify if needed, persist.

    Returns the effective status string.
    """
    # 1. Load prior state
    prior_state = await _load_prior_state(watch_id)

    # 2. Evaluate with timeout
    evaluator = get_evaluator(watch_type)
    if evaluator is None:
        eval_result = EvalResult(
            watch_id=watch_id,
            status="error",
            reason=f"Unknown watch type: {watch_type}",
        )
    else:
        # For content_change, pass prior observed hash as threshold_text
        effective_threshold_text = threshold_text
        if watch_type == "content_change":
            effective_threshold_text = prior_state.get("last_observed_text")

        try:
            exec_tool = tool_caller or _make_tool_executor(user_id)

            eval_result = await asyncio.wait_for(
                evaluator.evaluate(
                    watch_id=watch_id,
                    target=target,
                    threshold_numeric=threshold_numeric,
                    threshold_text=effective_threshold_text,
                    execute_tool=exec_tool,
                    user_id=user_id,
                    prompt_override=prompt_override,
                ),
                timeout=WATCH_EVAL_TIMEOUT,
            )
        except asyncio.TimeoutError:
            eval_result = EvalResult(
                watch_id=watch_id,
                status="error",
                reason="Evaluation timed out",
                error_transient=True,
            )
        except Exception as e:
            eval_result = EvalResult(
                watch_id=watch_id,
                status="error",
                reason=f"Evaluator crashed: {e}",
                error_transient=True,
            )

    # 3. Apply hysteresis
    effective_status = _apply_hysteresis(
        raw_status=eval_result.status,
        prior_status=prior_state.get("last_status"),
        observed_numeric=eval_result.observed_numeric,
        threshold_numeric=threshold_numeric,
        hysteresis_pct=hysteresis_pct,
        watch_type=watch_type,
    )

    # 4. Should notify?
    should_notify, event_status = _should_notify(
        effective_status=effective_status,
        prior_state=prior_state,
        cooldown_minutes=cooldown_minutes,
    )

    # 5. Send notification
    notified = False
    if should_notify:
        notified = await _send_watch_notification(
            user_id=user_id,
            watch_id=watch_id,
            watch_name=watch_name,
            watch_type=watch_type,
            skill_name=skill_name,
            reason=eval_result.reason,
            date_et=date_et,
            scheduled_time=scheduled_time,
        )

    # Override status if notification is intentionally suppressed
    final_status = (
        event_status
        if event_status in ("skipped_cooldown", "skipped_acknowledged")
        else effective_status
    )

    # 6. Persist state
    await _persist_state_and_event(
        watch_id=watch_id,
        result=EvalResult(
            watch_id=watch_id,
            status=final_status,
            observed_numeric=eval_result.observed_numeric,
            observed_text=eval_result.observed_text,
            reason=eval_result.reason,
        ),
        date_et=date_et,
        scheduled_time=scheduled_time,
        notified=notified,
    )

    logger.info(
        "[WATCHES] %s (%s): %s → %s (notify=%s, skill=%s)",
        watch_name,
        watch_id[:8],
        eval_result.status,
        final_status,
        notified,
        skill_name or "none",
    )
    return final_status


# ─────────────────────────────────────────────────────────────────────────────
# Hysteresis
# ─────────────────────────────────────────────────────────────────────────────


def _apply_hysteresis(
    *,
    raw_status: str,
    prior_status: Optional[str],
    observed_numeric: Optional[Decimal],
    threshold_numeric: Optional[Decimal],
    hysteresis_pct: Decimal,
    watch_type: str,
) -> str:
    """Apply hysteresis band to prevent oscillation at threshold boundary."""
    if raw_status != "ok" or prior_status != "triggered":
        return raw_status

    if hysteresis_pct <= 0 or threshold_numeric is None or observed_numeric is None:
        return raw_status

    # Calculate recovery threshold
    if watch_type == "price_below":
        # Price must rise above threshold * (1 + hysteresis%) to clear
        recovery = threshold_numeric * (1 + hysteresis_pct / 100)
        if observed_numeric < recovery:
            return "triggered"  # Sticky
    elif watch_type == "price_above":
        # Price must drop below threshold * (1 - hysteresis%) to clear
        recovery = threshold_numeric * (1 - hysteresis_pct / 100)
        if observed_numeric > recovery:
            return "triggered"  # Sticky
    elif watch_type == "metric_drop_pct":
        # Drop must reduce below threshold * (1 - hysteresis%) to clear
        recovery = threshold_numeric * (1 - hysteresis_pct / 100)
        if observed_numeric > recovery:
            return "triggered"  # Sticky

    return "ok"


# ─────────────────────────────────────────────────────────────────────────────
# Notification decision
# ─────────────────────────────────────────────────────────────────────────────


def _should_notify(
    *,
    effective_status: str,
    prior_state: Dict[str, Any],
    cooldown_minutes: int,
) -> tuple:
    """Determine if notification should be sent.

    Returns (should_notify: bool, event_status: str).
    event_status may be "skipped_cooldown" if cooldown suppressed notification.
    """
    if effective_status != "triggered":
        return False, effective_status

    # LOBSTER-07: suppress re-notification if acknowledged but not yet resolved
    acknowledged_at = prior_state.get("acknowledged_at")
    resolved_at = prior_state.get("resolved_at")
    if acknowledged_at is not None and resolved_at is None:
        return False, "skipped_acknowledged"

    # Cooldown check
    last_notified_at = prior_state.get("last_notified_at")
    if last_notified_at is not None and cooldown_minutes > 0:
        now = datetime.now(ET)
        if isinstance(last_notified_at, str):
            from datetime import datetime as dt

            last_notified_at = dt.fromisoformat(last_notified_at)
        if last_notified_at.tzinfo is None:
            last_notified_at = last_notified_at.replace(tzinfo=ET)

        from datetime import timedelta

        if now < last_notified_at + timedelta(minutes=cooldown_minutes):
            return False, "skipped_cooldown"

    # Status transition check: only notify on transition to triggered
    if prior_state.get("last_status") == "triggered":
        return False, effective_status

    return True, effective_status


# ─────────────────────────────────────────────────────────────────────────────
# Notification dispatch
# ─────────────────────────────────────────────────────────────────────────────


async def _send_watch_notification(
    *,
    user_id: str,
    watch_id: str,
    watch_name: str,
    watch_type: str = "unknown",
    skill_name: Optional[str] = None,
    reason: str,
    date_et,
    scheduled_time: str,
) -> bool:
    """Send notification via NotificationOrchestrator. Returns True on success."""
    try:
        from app.services.notification_orchestrator import NotificationOrchestrator

        # Append skill hint to notification body so recipient knows which skill to invoke
        body = reason
        if skill_name:
            body = f"{reason}\n\nSuggested skill: {skill_name}"

        # LOBSTER-13: Build seed_message for tap-to-conversation
        seed_message = (
            f"[WATCH ALERT] {watch_name} ({watch_type}) triggered.\n"
            f"Reason: {reason}\n"
            f"Watch ID: {watch_id}\n\n"
            f"Please investigate this alert and provide a summary of what happened."
        )

        extra_payload = {
            "notification_type": "watch_alert",
            "watch_id": watch_id,
            "watch_name": watch_name,
            "seed_message": seed_message,
        }

        orchestrator = NotificationOrchestrator.get_instance()
        await orchestrator.dispatch(
            user_id=user_id,
            title=f"Watch: {watch_name}",
            body=body,
            event_type="immediate",
            priority="normal",
            dedupe_key=f"watch-{watch_id}-{date_et}-{scheduled_time}",
            payload={"extra_payload": extra_payload},
        )
        logger.info(
            "[WATCHES] Notification sent for %s (skill_hint=%s)",
            watch_name,
            skill_name or "none",
        )
        return True
    except Exception:
        logger.exception(
            "[WATCHES] Notification dispatch failed for watch %s", watch_id
        )
        return False


# ─────────────────────────────────────────────────────────────────────────────
# State persistence
# ─────────────────────────────────────────────────────────────────────────────


async def _load_prior_state(watch_id: str) -> Dict[str, Any]:
    """Load the current state for a watch. Returns empty dict if no state exists."""
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT last_status, last_notified_at, consecutive_errors,
                       last_observed_text, acknowledged_at, resolved_at
                FROM heartbeat_watch_state
                WHERE watch_id = CAST(:watch_id AS uuid)
            """),
            {"watch_id": watch_id},
        )
        row = result.fetchone()
        if row is None:
            return {}
        return {
            "last_status": row[0],
            "last_notified_at": row[1],
            "consecutive_errors": row[2] or 0,
            "last_observed_text": row[3],
            "acknowledged_at": row[4],
            "resolved_at": row[5],
        }


async def _persist_state_and_event(
    *,
    watch_id: str,
    result: EvalResult,
    date_et,
    scheduled_time: str,
    notified: bool,
) -> None:
    """Persist watch state (upsert) and audit event (upsert)."""
    async with get_db_session() as db:
        # Upsert state
        await db.execute(
            text("""
                INSERT INTO heartbeat_watch_state
                    (watch_id, last_status, last_observed_numeric, last_observed_text,
                     last_reason, last_evaluated_at, last_notified_at,
                     consecutive_errors, updated_at)
                VALUES
                    (CAST(:watch_id AS uuid), :status, :observed_numeric, :observed_text,
                     :reason, NOW(),
                     CASE WHEN :notified THEN NOW() ELSE NULL END,
                     CASE WHEN :is_error THEN 1 ELSE 0 END,
                     NOW())
                ON CONFLICT (watch_id) DO UPDATE SET
                    last_status = EXCLUDED.last_status,
                    last_observed_numeric = EXCLUDED.last_observed_numeric,
                    last_observed_text = EXCLUDED.last_observed_text,
                    last_reason = EXCLUDED.last_reason,
                    last_evaluated_at = NOW(),
                    last_notified_at = CASE
                        WHEN :notified THEN NOW()
                        ELSE heartbeat_watch_state.last_notified_at
                    END,
                    consecutive_errors = CASE
                        WHEN EXCLUDED.last_status = 'error'
                            THEN heartbeat_watch_state.consecutive_errors + 1
                        ELSE 0
                    END,
                    updated_at = NOW()
            """),
            {
                "watch_id": watch_id,
                "status": result.status,
                "observed_numeric": result.observed_numeric,
                "observed_text": result.observed_text,
                "reason": result.reason,
                "notified": notified,
                "is_error": result.status == "error",
            },
        )

        # Upsert event
        await db.execute(
            text("""
                INSERT INTO heartbeat_watch_events
                    (watch_id, scheduled_date_et, scheduled_time, status,
                     observed_numeric, observed_text, reason)
                VALUES
                    (CAST(:watch_id AS uuid), :date_et, :time, :status,
                     :observed_numeric, :observed_text, :reason)
                ON CONFLICT (watch_id, scheduled_date_et, scheduled_time)
                DO UPDATE SET
                    status = EXCLUDED.status,
                    observed_numeric = EXCLUDED.observed_numeric,
                    observed_text = EXCLUDED.observed_text,
                    reason = EXCLUDED.reason
            """),
            {
                "watch_id": watch_id,
                "date_et": date_et,
                "time": scheduled_time,
                "status": result.status,
                "observed_numeric": result.observed_numeric,
                "observed_text": result.observed_text,
                "reason": result.reason,
            },
        )


# ─────────────────────────────────────────────────────────────────────────────
# Tool executor factory
# ─────────────────────────────────────────────────────────────────────────────


def _make_tool_executor(user_id: str):
    """Create an async callable that wraps execute_tool_call for evaluators."""

    async def _exec(tool_name: str, tool_args: dict, uid: str) -> dict:
        from app.routers.chat import execute_tool_call

        return await execute_tool_call(
            function_name=tool_name,
            arguments=tool_args,
            user_query="[watch]",
            user_id=uid,
            source="watch",
        )

    return _exec


# ─────────────────────────────────────────────────────────────────────────────
# Serialization helpers
# ─────────────────────────────────────────────────────────────────────────────


def _json_dumps(obj: Any) -> str:
    """Serialize to JSON string for JSONB columns."""
    import json

    if isinstance(obj, str):
        return obj
    return json.dumps(obj)


def _to_decimal(val: Any) -> Optional[Decimal]:
    """Convert to Decimal or return None."""
    if val is None:
        return None
    if isinstance(val, Decimal):
        return val
    try:
        return Decimal(str(val))
    except Exception:
        return None


def _decimal_to_str(val: Any) -> Optional[str]:
    """Convert Decimal to string for JSON serialization."""
    if val is None:
        return None
    return str(val)


def _row_to_watch_dict(row) -> Dict[str, Any]:
    """Convert a SQL result row to a watch dict."""
    d = {
        "id": row[0],
        "name": row[1],
        "enabled": row[2],
        "watch_type": row[3],
        "schedule_slots": list(row[4]) if row[4] else [],
        "target": row[5] if isinstance(row[5], dict) else {},
        "threshold_numeric": _decimal_to_str(row[6]),
        "threshold_text": row[7],
        "currency": row[8],
        "skill_name": row[9],
        "cooldown_minutes": row[10],
        "hysteresis_pct": _decimal_to_str(row[11]),
        "prompt_override": row[12],
        "created_at": row[13].isoformat() if row[13] else None,
        "updated_at": row[14].isoformat() if row[14] else None,
    }
    # LOBSTER-07: include flexible scheduling columns if present
    if len(row) > 15:
        d["schedule_mode"] = row[15] or "slot"
        d["interval_minutes"] = row[16]
        d["cron_expression"] = row[17]
    return d


# ─────────────────────────────────────────────────────────────────────────────
# Interval / Cron watch execution (LOBSTER-07)
# ─────────────────────────────────────────────────────────────────────────────


def _is_interval_due(last_interval_run, interval_minutes: int) -> bool:
    """Check if an interval watch is due for execution."""
    if last_interval_run is None:
        return True  # never run before
    now = datetime.now(ET)
    if isinstance(last_interval_run, str):
        last_interval_run = datetime.fromisoformat(last_interval_run)
    if last_interval_run.tzinfo is None:
        last_interval_run = last_interval_run.replace(tzinfo=ET)
    from datetime import timedelta

    return now >= last_interval_run + timedelta(minutes=interval_minutes)


def _is_cron_due(last_interval_run, cron_expression: str) -> bool:
    """Check if a cron-scheduled watch is due for execution."""
    try:
        from croniter import croniter
    except ImportError:
        logger.warning("[WATCH] croniter not installed, skipping cron watch")
        return False

    now = datetime.now(ET)
    if last_interval_run is None:
        # First run: check if we're past the first cron occurrence
        return True
    if isinstance(last_interval_run, str):
        last_interval_run = datetime.fromisoformat(last_interval_run)
    if last_interval_run.tzinfo is None:
        last_interval_run = last_interval_run.replace(tzinfo=ET)

    cron = croniter(cron_expression, last_interval_run)
    next_run = cron.get_next(datetime)
    return now >= next_run


async def run_interval_watches(user_id: str, tool_caller) -> int:
    """Find and evaluate due interval/cron watches.

    Returns the number of watches evaluated.
    """
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT
                    CAST(w.id AS text), w.name, w.enabled, w.watch_type,
                    w.schedule_slots, w.target, w.threshold_numeric,
                    w.threshold_text, w.currency, w.skill_name,
                    w.cooldown_minutes, w.hysteresis_pct, w.prompt_override,
                    w.created_at, w.updated_at,
                    w.schedule_mode, w.interval_minutes, w.cron_expression,
                    s.last_interval_run
                FROM heartbeat_watches w
                LEFT JOIN heartbeat_watch_state s ON s.watch_id = w.id
                WHERE w.user_id = :user_id
                  AND w.enabled = true
                  AND w.schedule_mode IN ('interval', 'cron')
            """),
            {"user_id": user_id},
        )
        rows = result.fetchall()

    evaluated = 0
    for row in rows:
        watch = _row_to_watch_dict(row)
        last_interval_run = row[18] if len(row) > 18 else None
        schedule_mode = watch.get("schedule_mode", "slot")

        is_due = False
        if schedule_mode == "interval":
            interval = watch.get("interval_minutes")
            if interval and interval > 0:
                is_due = _is_interval_due(last_interval_run, interval)
        elif schedule_mode == "cron":
            cron_expr = watch.get("cron_expression")
            if cron_expr:
                is_due = _is_cron_due(last_interval_run, cron_expr)

        if not is_due:
            continue

        logger.info(
            "[WATCH] Interval/cron watch due: %s (%s)", watch["name"], schedule_mode
        )

        # Evaluate the watch (reuse existing pipeline)
        date_et = datetime.now(ET).date()
        scheduled_time = datetime.now(ET).strftime("%H:%M")
        try:
            await _evaluate_single_watch(
                watch_id=watch["id"],
                watch_name=watch["name"],
                watch_type=watch["watch_type"],
                target=watch["target"],
                threshold_numeric=_to_decimal(watch.get("threshold_numeric")),
                threshold_text=watch.get("threshold_text"),
                skill_name=watch.get("skill_name"),
                cooldown_minutes=watch.get("cooldown_minutes", 720),
                hysteresis_pct=_to_decimal(watch.get("hysteresis_pct", 0))
                or Decimal("0"),
                prompt_override=watch.get("prompt_override"),
                user_id=user_id,
                date_et=date_et,
                scheduled_time=scheduled_time,
                tool_caller=tool_caller,
            )
        except Exception as e:
            logger.error("[WATCH] Interval watch error for %s: %s", watch["name"], e)

        # Update last_interval_run
        async with get_db_session() as db:
            await db.execute(
                text("""
                    INSERT INTO heartbeat_watch_state (watch_id, last_interval_run, updated_at)
                    VALUES (CAST(:watch_id AS uuid), NOW(), NOW())
                    ON CONFLICT (watch_id)
                    DO UPDATE SET last_interval_run = NOW(), updated_at = NOW()
                """),
                {"watch_id": watch["id"]},
            )
        evaluated += 1

    return evaluated


# ─────────────────────────────────────────────────────────────────────────────
# Alert lifecycle (LOBSTER-07)
# ─────────────────────────────────────────────────────────────────────────────


async def acknowledge_watch(watch_id: str, user_id: str) -> bool:
    """Mark a triggered watch as acknowledged (suppresses re-notification)."""
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                UPDATE heartbeat_watch_state
                SET acknowledged_at = NOW(),
                    acknowledged_by = :user_id,
                    updated_at = NOW()
                WHERE watch_id = CAST(:watch_id AS uuid)
                  AND EXISTS (
                      SELECT 1
                      FROM heartbeat_watches w
                      WHERE w.id = heartbeat_watch_state.watch_id
                        AND w.user_id = :user_id
                  )
                  AND last_status IN ('triggered', 'skipped_cooldown', 'skipped_acknowledged')
                  AND acknowledged_at IS NULL
            """),
            {"watch_id": watch_id, "user_id": user_id},
        )
        return result.rowcount > 0


async def resolve_watch(watch_id: str, user_id: str) -> bool:
    """Mark a triggered watch as resolved (clears acknowledged, resets for next trigger)."""
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                UPDATE heartbeat_watch_state
                SET resolved_at = NOW(),
                    acknowledged_at = NULL,
                    acknowledged_by = NULL,
                    last_status = 'ok',
                    updated_at = NOW()
                WHERE watch_id = CAST(:watch_id AS uuid)
                  AND EXISTS (
                      SELECT 1
                      FROM heartbeat_watches w
                      WHERE w.id = heartbeat_watch_state.watch_id
                        AND w.user_id = :user_id
                  )
                  AND (
                      acknowledged_at IS NOT NULL
                      OR last_status IN ('triggered', 'skipped_cooldown', 'skipped_acknowledged')
                  )
            """),
            {"watch_id": watch_id, "user_id": user_id},
        )
        return result.rowcount > 0
