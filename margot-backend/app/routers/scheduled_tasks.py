"""Scheduled Tasks CRUD + control endpoints.

All endpoints live under /api/scheduled-tasks.
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.config import settings
from app.database import get_db_session
from app.routers.devices import get_user_id
from app.workers.execution_presets import (
    VALID_PRESETS,
    resolve_preset,
    check_runtime_needs_upgrade,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scheduled-tasks")

# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

VALID_SCHEDULE_MODES = {"once", "daily", "weekly", "monthly", "interval", "cron"}
VALID_STATUSES = {"active", "paused", "completed", "failed"}


class CreateTaskRequest(BaseModel):
    name: str
    description: Optional[str] = None
    schedule_mode: str = "once"
    due_at: Optional[str] = None
    time_of_day: Optional[str] = None
    day_of_week: Optional[int] = None
    day_of_month: Optional[int] = None
    interval_minutes: Optional[int] = None
    cron_expression: Optional[str] = None
    timezone: str = "America/New_York"
    prompt: str
    tool_allowlist: Optional[list[str]] = None
    max_iterations: int = 10
    timeout_seconds: int = 120
    notify_on_failure: bool = True
    notify_on_success: bool = False
    metadata: Optional[dict] = None
    tags: Optional[list[str]] = None
    # V2 fields
    execution_preset: str = "standard"
    continuation_enabled: Optional[bool] = None  # None = derive from preset
    max_total_runtime_seconds: Optional[int] = None  # None = derive from preset


class UpdateTaskRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    schedule_mode: Optional[str] = None
    due_at: Optional[str] = None
    time_of_day: Optional[str] = None
    day_of_week: Optional[int] = None
    day_of_month: Optional[int] = None
    interval_minutes: Optional[int] = None
    cron_expression: Optional[str] = None
    timezone: Optional[str] = None
    prompt: Optional[str] = None
    tool_allowlist: Optional[list[str]] = None
    max_iterations: Optional[int] = None
    timeout_seconds: Optional[int] = None
    notify_on_failure: Optional[bool] = None
    notify_on_success: Optional[bool] = None
    metadata: Optional[dict] = None
    tags: Optional[list[str]] = None
    # V2 fields
    execution_preset: Optional[str] = None
    continuation_enabled: Optional[bool] = None
    max_total_runtime_seconds: Optional[int] = None


# ---------------------------------------------------------------------------
# Schedule helpers
# ---------------------------------------------------------------------------

SCHEDULE_FIELDS = {
    "schedule_mode",
    "due_at",
    "time_of_day",
    "day_of_week",
    "day_of_month",
    "interval_minutes",
    "cron_expression",
    "timezone",
}


def compute_next_run(
    task: dict, after: Optional[datetime] = None
) -> Optional[datetime]:
    """Compute the next execution time for a task (returns UTC datetime)."""
    tz = ZoneInfo(task.get("timezone") or "America/New_York")
    now = (after or datetime.now(timezone.utc)).astimezone(tz)
    mode = task["schedule_mode"]

    if mode == "once":
        if (task.get("run_count") or 0) > 0:
            return None
        due = task.get("due_at")
        if due and isinstance(due, str):
            due = datetime.fromisoformat(due)
        return due

    if mode == "daily":
        h, m = _parse_time(task.get("time_of_day", "09:00"))
        next_t = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if next_t <= now:
            next_t += timedelta(days=1)
        return next_t.astimezone(timezone.utc)

    if mode == "weekly":
        h, m = _parse_time(task.get("time_of_day", "09:00"))
        dow = task.get("day_of_week", 0)
        days_ahead = (dow - now.weekday()) % 7
        next_t = now.replace(hour=h, minute=m, second=0, microsecond=0)
        next_t += timedelta(days=days_ahead)
        if next_t <= now:
            next_t += timedelta(weeks=1)
        return next_t.astimezone(timezone.utc)

    if mode == "monthly":
        h, m = _parse_time(task.get("time_of_day", "09:00"))
        dom = task.get("day_of_month", 1)
        try:
            next_t = now.replace(day=dom, hour=h, minute=m, second=0, microsecond=0)
        except ValueError:
            # day_of_month exceeds days in current month — advance
            next_t = _advance_month(now, dom, h, m)
        if next_t <= now:
            next_t = _advance_month(now, dom, h, m)
        return next_t.astimezone(timezone.utc)

    if mode == "interval":
        mins = task.get("interval_minutes", 60)
        base = (
            task.get("last_run_at")
            or task.get("created_at")
            or datetime.now(timezone.utc)
        )
        if isinstance(base, str):
            base = datetime.fromisoformat(base)
        if base.tzinfo is None:
            base = base.replace(tzinfo=timezone.utc)
        return base + timedelta(minutes=mins)

    if mode == "cron":
        try:
            from croniter import croniter

            expr = task.get("cron_expression", "0 9 * * *")
            return croniter(expr, now).get_next(datetime).astimezone(timezone.utc)
        except Exception:
            return None

    return None


def _parse_time(tod: str) -> tuple[int, int]:
    parts = (tod or "09:00").split(":")
    return int(parts[0]), int(parts[1]) if len(parts) > 1 else 0


def _advance_month(dt: datetime, day: int, hour: int, minute: int) -> datetime:
    if dt.month == 12:
        y, m = dt.year + 1, 1
    else:
        y, m = dt.year, dt.month + 1
    import calendar

    max_day = calendar.monthrange(y, m)[1]
    return dt.replace(
        year=y,
        month=m,
        day=min(day, max_day),
        hour=hour,
        minute=minute,
        second=0,
        microsecond=0,
    )


def format_schedule_display(task: dict) -> str:
    """Human-readable schedule string."""
    mode = task.get("schedule_mode", "once")
    tz_name = task.get("timezone", "America/New_York")
    tz_abbr = _tz_abbr(tz_name)
    tod = task.get("time_of_day")
    tod_display = _format_tod(tod) if tod else ""

    if mode == "once":
        due = task.get("due_at")
        if due:
            if isinstance(due, str):
                due = datetime.fromisoformat(due)
            return f"Once at {due.strftime('%b %d, %Y %I:%M %p')} {tz_abbr}"
        return "Once (manual trigger)"

    if mode == "daily":
        return f"Daily at {tod_display} {tz_abbr}"

    if mode == "weekly":
        dow = task.get("day_of_week", 0)
        day_names = [
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        ]
        day_name = day_names[dow] if 0 <= dow <= 6 else "Monday"
        return f"Weekly on {day_name} at {tod_display} {tz_abbr}"

    if mode == "monthly":
        dom = task.get("day_of_month", 1)
        suffix = _ordinal_suffix(dom)
        return f"Monthly on the {dom}{suffix} at {tod_display} {tz_abbr}"

    if mode == "interval":
        mins = task.get("interval_minutes", 60)
        if mins >= 1440 and mins % 1440 == 0:
            return f"Every {mins // 1440} day{'s' if mins // 1440 > 1 else ''}"
        if mins >= 60 and mins % 60 == 0:
            return f"Every {mins // 60} hour{'s' if mins // 60 > 1 else ''}"
        return f"Every {mins} minute{'s' if mins > 1 else ''}"

    if mode == "cron":
        return f"Cron: {task.get('cron_expression', '* * * * *')}"

    return mode.capitalize()


def _format_tod(tod: str) -> str:
    h, m = _parse_time(tod)
    suffix = "AM" if h < 12 else "PM"
    display_h = h % 12 or 12
    return f"{display_h}:{m:02d} {suffix}"


def _tz_abbr(tz_name: str) -> str:
    try:
        tz = ZoneInfo(tz_name)
        return datetime.now(tz).strftime("%Z")
    except Exception:
        return "ET"


def _ordinal_suffix(n: int) -> str:
    if 11 <= n <= 13:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def _serialize_json(val) -> str:
    """Serialize a value to JSON string for CAST(:param AS jsonb) usage."""
    if val is None:
        return "{}"
    if isinstance(val, str):
        return val
    return json.dumps(val)


def _normalize_tags(tags: Optional[list[str] | str]) -> list[str]:
    """Normalize task tags to unique lowercase strings."""
    if tags is None:
        return []

    if isinstance(tags, str):
        tags = [tags]
    if not isinstance(tags, list):
        return []

    normalized: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        if not isinstance(tag, str):
            continue
        clean = tag.strip().lower()
        if not clean or clean in seen:
            continue
        normalized.append(clean)
        seen.add(clean)

    return normalized


def _merge_metadata_tags(
    metadata: Optional[dict],
    tags: Optional[list[str] | str],
    *,
    tags_provided: bool,
) -> dict:
    """Merge normalized tags into metadata, removing tags when explicitly empty."""
    merged = dict(metadata) if isinstance(metadata, dict) else {}
    if not tags_provided:
        return merged

    normalized_tags = _normalize_tags(tags)
    if normalized_tags:
        merged["tags"] = normalized_tags
    else:
        merged.pop("tags", None)
    return merged


def _extract_tags_from_metadata(metadata: Optional[dict]) -> list[str]:
    """Extract normalized tags from task metadata for API responses."""
    if not isinstance(metadata, dict):
        return []
    return _normalize_tags(metadata.get("tags"))


def _normalize_execution_run_diagnostics(value: object) -> dict:
    """Normalize task execution diagnostics payload from DB row."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            return {}
    return {}


def _task_response(row: dict) -> dict:
    """Format a DB row into an API response dict."""
    current_eid = row.get("current_execution_id")
    lease_exp = row.get("lease_expires_at")
    now_utc = datetime.now(timezone.utc)
    stale_running = (
        bool(row.get("is_running")) and bool(lease_exp) and lease_exp <= now_utc
    )
    is_running = bool(row.get("is_running")) and not stale_running
    cancellation_requested_at = row.get("cancellation_requested_at")
    if stale_running:
        # A lease-expired run is no longer actively running; suppress stale
        # stop indicators so UI does not get stuck in "Stopping...".
        cancellation_requested_at = None

    metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    return {
        "id": str(row["id"]),
        "name": row["name"],
        "description": row.get("description"),
        "schedule_mode": row["schedule_mode"],
        "schedule_display": format_schedule_display(row),
        "status": row["status"],
        "is_running": is_running,
        "prompt": row.get("prompt"),
        "tool_allowlist": row.get("tool_allowlist"),
        "max_iterations": row.get("max_iterations"),
        "timeout_seconds": row.get("timeout_seconds"),
        "timezone": row.get("timezone"),
        "due_at": row.get("due_at").isoformat() if row.get("due_at") else None,
        "time_of_day": row.get("time_of_day"),
        "day_of_week": row.get("day_of_week"),
        "day_of_month": row.get("day_of_month"),
        "interval_minutes": row.get("interval_minutes"),
        "cron_expression": row.get("cron_expression"),
        "last_run_at": row.get("last_run_at").isoformat()
        if row.get("last_run_at")
        else None,
        "last_run_status": row.get("last_run_status"),
        "last_run_summary": row.get("last_run_summary"),
        "last_error": row.get("last_error"),
        "next_run_at": row.get("next_run_at").isoformat()
        if row.get("next_run_at")
        else None,
        "run_count": row.get("run_count", 0),
        "error_count": row.get("error_count", 0),
        "consecutive_errors": row.get("consecutive_errors", 0),
        "notify_on_failure": row.get("notify_on_failure", True),
        "notify_on_success": row.get("notify_on_success", False),
        "metadata": metadata,
        "tags": _extract_tags_from_metadata(metadata),
        # V2 fields
        "execution_preset": row.get("execution_preset", "short"),
        "runtime_needs_upgrade": check_runtime_needs_upgrade(row),
        "continuation_enabled": row.get("continuation_enabled", False),
        "max_total_runtime_seconds": row.get("max_total_runtime_seconds"),
        "cancellation_requested_at": cancellation_requested_at.isoformat()
        if cancellation_requested_at
        else None,
        "current_execution_id": str(current_eid) if current_eid else None,
        "lease_expires_at": lease_exp.isoformat() if lease_exp else None,
        "created_at": row.get("created_at").isoformat()
        if row.get("created_at")
        else None,
        "updated_at": row.get("updated_at").isoformat()
        if row.get("updated_at")
        else None,
    }


def _execution_response(row: dict) -> dict:
    run_diagnostics = _normalize_execution_run_diagnostics(row.get("run_diagnostics"))
    return {
        "id": str(row["id"]),
        "task_id": str(row["task_id"]),
        "status": row["status"],
        "summary": row.get("summary"),
        "error": row.get("error"),
        "tool_calls": row.get("tool_calls", 0),
        "iterations": row.get("iterations", 0),
        "duration_ms": row.get("duration_ms"),
        "notification_sent": row.get("notification_sent", False),
        "notification_type": row.get("notification_type"),
        # V2 fields
        "slice_count": row.get("slice_count", 0),
        "continuation_count": row.get("continuation_count", 0),
        "max_runtime_reached": row.get("max_runtime_reached", False),
        "run_diagnostics": run_diagnostics,
        "started_at": row.get("started_at").isoformat()
        if row.get("started_at")
        else None,
        "completed_at": row.get("completed_at").isoformat()
        if row.get("completed_at")
        else None,
        "created_at": row.get("created_at").isoformat()
        if row.get("created_at")
        else None,
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/")
async def list_tasks(
    user_id: str = Depends(get_user_id),
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
):
    """List scheduled tasks with optional status filter."""
    async with get_db_session() as db:
        # Build query
        where = "WHERE user_id = :user_id"
        params: dict = {"user_id": user_id, "limit": limit, "offset": offset}
        if status and status in VALID_STATUSES:
            where += " AND status = :status"
            params["status"] = status

        result = await db.execute(
            text(f"""
                SELECT * FROM scheduled_tasks
                {where}
                ORDER BY
                    CASE status
                        WHEN 'active' THEN 0
                        WHEN 'paused' THEN 1
                        WHEN 'failed' THEN 2
                        WHEN 'completed' THEN 3
                    END,
                    next_run_at ASC NULLS LAST,
                    created_at DESC
                LIMIT :limit OFFSET :offset
            """),
            params,
        )
        rows = [dict(r) for r in result.mappings().all()]

        # Counts
        count_result = await db.execute(
            text("""
                SELECT
                    COUNT(*) FILTER (WHERE status = 'active') AS active,
                    COUNT(*) FILTER (WHERE status = 'paused') AS paused,
                    COUNT(*) FILTER (WHERE status = 'failed') AS failed,
                    COUNT(*) FILTER (WHERE status = 'completed') AS completed,
                    COUNT(*) AS total
                FROM scheduled_tasks
                WHERE user_id = :user_id
            """),
            {"user_id": user_id},
        )
        counts_row = count_result.mappings().first()

    return {
        "tasks": [_task_response(r) for r in rows],
        "total": counts_row["total"],
        "counts": {
            "active": counts_row["active"],
            "paused": counts_row["paused"],
            "failed": counts_row["failed"],
            "completed": counts_row["completed"],
        },
    }


@router.post("/", status_code=201)
async def create_task(
    body: CreateTaskRequest,
    user_id: str = Depends(get_user_id),
):
    """Create a new scheduled task."""
    if not body.name.strip():
        raise HTTPException(status_code=422, detail="Name is required")
    if not body.prompt.strip():
        raise HTTPException(status_code=422, detail="Prompt is required")
    if body.schedule_mode not in VALID_SCHEDULE_MODES:
        raise HTTPException(
            status_code=422, detail=f"Invalid schedule_mode: {body.schedule_mode}"
        )
    if body.execution_preset not in VALID_PRESETS:
        raise HTTPException(
            status_code=422, detail=f"Invalid execution_preset: {body.execution_preset}"
        )

    # Resolve preset to derive defaults for fields the client didn't send.
    # This is a write-time convenience — the executor re-resolves at runtime
    # (see execution_presets.py header for why both call sites exist).
    preset_task = {
        "execution_preset": body.execution_preset,
        "timeout_seconds": body.timeout_seconds,
        "max_iterations": body.max_iterations,
        "continuation_enabled": body.continuation_enabled,
        "max_total_runtime_seconds": body.max_total_runtime_seconds,
    }
    resolved = resolve_preset(preset_task)

    # For non-custom presets, override timeout/iterations from resolved values
    effective_timeout = body.timeout_seconds
    effective_iterations = body.max_iterations
    if body.execution_preset != "custom":
        effective_timeout = resolved["attempt_timeout_seconds"]
        effective_iterations = resolved["attempt_max_iterations"]

    continuation_enabled = (
        body.continuation_enabled
        if body.continuation_enabled is not None
        else resolved["continuation_enabled"]
    )
    max_total_runtime = (
        body.max_total_runtime_seconds
        if body.max_total_runtime_seconds is not None
        else resolved["max_total_runtime_seconds"]
    )

    async with get_db_session() as db:
        # Enforce 25 active tasks limit
        count_result = await db.execute(
            text(
                "SELECT COUNT(*) FROM scheduled_tasks WHERE user_id = :uid AND status = 'active'"
            ),
            {"uid": user_id},
        )
        active_count = count_result.scalar() or 0
        if active_count >= 25:
            raise HTTPException(
                status_code=409, detail="Maximum of 25 active tasks reached"
            )

        task_id = uuid4()
        task_dict = body.model_dump()
        merged_metadata = _merge_metadata_tags(
            body.metadata,
            body.tags,
            tags_provided=body.tags is not None,
        )
        task_dict["id"] = task_id
        task_dict["user_id"] = user_id
        # run_count tracks completed executions (not individual slices).
        # Incremented by task_executor._release_task only on terminal
        # completion — continuation slices do not bump it.
        # For "once" mode, compute_next_run returns None when run_count > 0.
        task_dict["run_count"] = 0

        # Parse due_at if provided
        if task_dict.get("due_at") and isinstance(task_dict["due_at"], str):
            task_dict["due_at"] = datetime.fromisoformat(task_dict["due_at"])

        next_run = compute_next_run(task_dict)

        result = await db.execute(
            text("""
                INSERT INTO scheduled_tasks (
                    id, user_id, name, description,
                    schedule_mode, due_at, time_of_day, day_of_week, day_of_month,
                    interval_minutes, cron_expression, timezone,
                    prompt, tool_allowlist, max_iterations, timeout_seconds,
                    notify_on_failure, notify_on_success, metadata,
                    execution_preset, continuation_enabled, max_total_runtime_seconds,
                    next_run_at, status
                ) VALUES (
                    :id, :user_id, :name, :description,
                    :schedule_mode, :due_at, :time_of_day, :day_of_week, :day_of_month,
                    :interval_minutes, :cron_expression, :timezone,
                    :prompt, :tool_allowlist, :max_iterations, :timeout_seconds,
                    :notify_on_failure, :notify_on_success, CAST(:metadata AS jsonb),
                    :execution_preset, :continuation_enabled, :max_total_runtime_seconds,
                    :next_run_at, 'active'
                )
                RETURNING *
            """),
            {
                "id": task_id,
                "user_id": user_id,
                "name": body.name.strip(),
                "description": body.description,
                "schedule_mode": body.schedule_mode,
                "due_at": task_dict["due_at"] if body.schedule_mode == "once" else None,
                "time_of_day": body.time_of_day,
                "day_of_week": body.day_of_week,
                "day_of_month": body.day_of_month,
                "interval_minutes": body.interval_minutes,
                "cron_expression": body.cron_expression,
                "timezone": body.timezone,
                "prompt": body.prompt.strip(),
                "tool_allowlist": body.tool_allowlist,
                "max_iterations": effective_iterations,
                "timeout_seconds": effective_timeout,
                "notify_on_failure": body.notify_on_failure,
                "notify_on_success": body.notify_on_success,
                "metadata": _serialize_json(merged_metadata),
                "execution_preset": body.execution_preset,
                "continuation_enabled": continuation_enabled,
                "max_total_runtime_seconds": max_total_runtime,
                "next_run_at": next_run,
            },
        )
        row = dict(result.mappings().first())

    logger.info(f"[TASKS] Created task {task_id} for user {user_id}: {body.name}")
    return _task_response(row)


@router.get("/{task_id}")
async def get_task(
    task_id: UUID,
    user_id: str = Depends(get_user_id),
    include_slices: bool = False,
):
    """Get a task with its last 20 executions (optionally with slices)."""
    async with get_db_session() as db:
        result = await db.execute(
            text("SELECT * FROM scheduled_tasks WHERE id = :id AND user_id = :uid"),
            {"id": task_id, "uid": user_id},
        )
        row = result.mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Task not found")

        # Fetch recent executions
        exec_result = await db.execute(
            text("""
                SELECT * FROM task_executions
                WHERE task_id = :tid
                ORDER BY created_at DESC
                LIMIT 20
            """),
            {"tid": task_id},
        )
        executions = [dict(r) for r in exec_result.mappings().all()]

        # Optionally fetch slices per execution
        slices_by_exec: dict = {}
        if include_slices and executions:
            exec_ids = [e["id"] for e in executions]
            slice_result = await db.execute(
                text("""
                    SELECT * FROM task_execution_slices
                    WHERE execution_id = ANY(:eids)
                    ORDER BY slice_index ASC
                """),
                {"eids": exec_ids},
            )
            for s in slice_result.mappings().all():
                sd = dict(s)
                eid = str(sd["execution_id"])
                slices_by_exec.setdefault(eid, []).append(
                    {
                        "id": str(sd["id"]),
                        "slice_index": sd["slice_index"],
                        "status": sd["status"],
                        "summary": sd.get("summary"),
                        "error": sd.get("error"),
                        "tool_calls": sd.get("tool_calls", 0),
                        "iterations": sd.get("iterations", 0),
                        "duration_ms": sd.get("duration_ms"),
                        "started_at": sd["started_at"].isoformat()
                        if sd.get("started_at")
                        else None,
                        "completed_at": sd["completed_at"].isoformat()
                        if sd.get("completed_at")
                        else None,
                    }
                )

    resp = _task_response(dict(row))
    exec_responses = [_execution_response(e) for e in executions]
    if include_slices:
        for er in exec_responses:
            er["slices"] = slices_by_exec.get(er["id"], [])
    resp["executions"] = exec_responses
    return resp


@router.patch("/{task_id}")
async def update_task(
    task_id: UUID,
    body: UpdateTaskRequest,
    user_id: str = Depends(get_user_id),
):
    """Update a task. Recomputes next_run_at if schedule fields changed."""
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="No fields to update")

    tags_provided = "tags" in updates
    tags_update = updates.pop("tags", None) if tags_provided else None

    if (
        "schedule_mode" in updates
        and updates["schedule_mode"] not in VALID_SCHEDULE_MODES
    ):
        raise HTTPException(
            status_code=422, detail=f"Invalid schedule_mode: {updates['schedule_mode']}"
        )

    async with get_db_session() as db:
        # Fetch current task
        result = await db.execute(
            text("SELECT * FROM scheduled_tasks WHERE id = :id AND user_id = :uid"),
            {"id": task_id, "uid": user_id},
        )
        row = result.mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Task not found")

        task_dict = dict(row)

        if tags_provided:
            metadata_source = updates.get("metadata", task_dict.get("metadata"))
            updates["metadata"] = _merge_metadata_tags(
                metadata_source,
                tags_update,
                tags_provided=True,
            )

        # Build SET clause dynamically
        set_parts = ["updated_at = NOW()"]
        params: dict = {"id": task_id, "uid": user_id}

        # Validate execution_preset if provided
        if (
            "execution_preset" in updates
            and updates["execution_preset"] not in VALID_PRESETS
        ):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid execution_preset: {updates['execution_preset']}",
            )

        # Re-derive effective timeout/iterations when preset changes
        if "execution_preset" in updates and updates["execution_preset"] != "custom":
            preset_task = {**task_dict, **updates}
            resolved = resolve_preset(preset_task)
            updates["timeout_seconds"] = resolved["attempt_timeout_seconds"]
            updates["max_iterations"] = resolved["attempt_max_iterations"]
            if "continuation_enabled" not in updates:
                updates["continuation_enabled"] = resolved["continuation_enabled"]
            if "max_total_runtime_seconds" not in updates:
                updates["max_total_runtime_seconds"] = resolved[
                    "max_total_runtime_seconds"
                ]

        updatable_fields = [
            "name",
            "description",
            "schedule_mode",
            "due_at",
            "time_of_day",
            "day_of_week",
            "day_of_month",
            "interval_minutes",
            "cron_expression",
            "timezone",
            "prompt",
            "tool_allowlist",
            "max_iterations",
            "timeout_seconds",
            "notify_on_failure",
            "notify_on_success",
            "metadata",
            "execution_preset",
            "continuation_enabled",
            "max_total_runtime_seconds",
        ]

        for field in updatable_fields:
            if field in updates:
                val = updates[field]
                if field == "due_at" and isinstance(val, str):
                    val = datetime.fromisoformat(val)
                if field == "metadata":
                    set_parts.append(f"{field} = CAST(:{field} AS jsonb)")
                    params[field] = _serialize_json(val)
                else:
                    set_parts.append(f"{field} = :{field}")
                    params[field] = val
                task_dict[field] = val

        # Recompute next_run_at if schedule fields changed
        schedule_changed = bool(SCHEDULE_FIELDS & set(updates.keys()))
        if schedule_changed:
            next_run = compute_next_run(task_dict)
            set_parts.append("next_run_at = :next_run_at")
            params["next_run_at"] = next_run

        set_clause = ", ".join(set_parts)
        result = await db.execute(
            text(f"""
                UPDATE scheduled_tasks
                SET {set_clause}
                WHERE id = :id AND user_id = :uid
                RETURNING *
            """),
            params,
        )
        updated = result.mappings().first()
        if not updated:
            raise HTTPException(status_code=404, detail="Task not found")

    return _task_response(dict(updated))


@router.delete("/{task_id}", status_code=204)
async def delete_task(
    task_id: UUID,
    user_id: str = Depends(get_user_id),
):
    """Delete a task (cascades to executions via FK)."""
    async with get_db_session() as db:
        result = await db.execute(
            text("DELETE FROM scheduled_tasks WHERE id = :id AND user_id = :uid"),
            {"id": task_id, "uid": user_id},
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Task not found")

    logger.info(f"[TASKS] Deleted task {task_id}")


@router.post("/{task_id}/pause")
async def pause_task(
    task_id: UUID,
    user_id: str = Depends(get_user_id),
):
    """Pause a task.

    If a run is currently in flight, also request cooperative cancellation so the
    run stops shortly after pause is pressed.
    """
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                UPDATE scheduled_tasks
                SET status = 'paused',
                    cancellation_requested_at = CASE
                        WHEN (
                            (is_running = TRUE AND (lease_expires_at IS NULL OR lease_expires_at > NOW()))
                            OR (is_running = FALSE AND current_execution_id IS NOT NULL)
                        ) THEN COALESCE(cancellation_requested_at, NOW())
                        ELSE NULL
                    END,
                    updated_at = NOW()
                WHERE id = :id AND user_id = :uid AND status IN ('active', 'failed')
                RETURNING *
            """),
            {"id": task_id, "uid": user_id},
        )
        row = result.mappings().first()
        if not row:
            raise HTTPException(
                status_code=404, detail="Task not found or not pausable"
            )

    return _task_response(dict(row))


@router.post("/{task_id}/resume")
async def resume_task(
    task_id: UUID,
    user_id: str = Depends(get_user_id),
):
    """Resume a paused/failed task. Resets consecutive_errors and recomputes next_run_at."""
    async with get_db_session() as db:
        result = await db.execute(
            text("SELECT * FROM scheduled_tasks WHERE id = :id AND user_id = :uid"),
            {"id": task_id, "uid": user_id},
        )
        row = result.mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Task not found")

        task_dict = dict(row)
        if task_dict["status"] not in ("paused", "failed"):
            raise HTTPException(status_code=409, detail="Task is not paused or failed")

        next_run = compute_next_run(task_dict)

        result = await db.execute(
            text("""
                UPDATE scheduled_tasks
                SET status = 'active',
                    consecutive_errors = 0,
                    next_run_at = :next_run,
                    cancellation_requested_at = NULL,
                    updated_at = NOW()
                WHERE id = :id AND user_id = :uid
                RETURNING *
            """),
            {"id": task_id, "uid": user_id, "next_run": next_run},
        )
        updated = result.mappings().first()

    return _task_response(dict(updated))


@router.post("/{task_id}/run", status_code=202)
async def run_task(
    task_id: UUID,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_user_id),
):
    """Manually trigger a task execution with atomic dedupe.

    Manual run lifecycle (differs from scheduler path):
    1. SELECT ... FOR UPDATE locks the task row to prevent race with the
       scheduler's _claim_batch or a concurrent manual trigger.
    2. If an active lease already exists, returns the existing execution_id
       (dedupe — the caller sees "already_running").
    3. Otherwise, pre-creates the task_executions row and sets the lease
       atomically INSIDE the transaction.  The executor receives
       pre_claimed_execution_id so it skips its own claim step.
    4. Background task dispatches executor with manual=True.

    The scheduler path differs: the executor itself creates the execution
    row during _claim_batch.  Manual runs pre-create it here so the API
    can return the execution_id synchronously.
    """
    async with get_db_session() as db:
        # Lock row to prevent manual-vs-scheduler race
        result = await db.execute(
            text("""
                SELECT * FROM scheduled_tasks
                WHERE id = :id AND user_id = :uid
                FOR UPDATE
            """),
            {"id": task_id, "uid": user_id},
        )
        row = result.mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Task not found")

        task_dict = dict(row)

        # Dedupe: if active lease exists, return current execution
        current_eid = task_dict.get("current_execution_id")
        if (
            task_dict["is_running"]
            and task_dict.get("lease_expires_at")
            and task_dict["lease_expires_at"] > datetime.now(timezone.utc)
            and current_eid is not None
        ):
            return JSONResponse(
                status_code=202,
                content={
                    "task_id": str(task_id),
                    "execution_id": str(current_eid),
                    "status": "already_running",
                    "message": "Task is already running",
                },
            )

        # Enforce daily execution limit
        exec_count_result = await db.execute(
            text("""
                SELECT COUNT(*) FROM task_executions
                WHERE user_id = :uid AND created_at >= NOW() - INTERVAL '24 hours'
            """),
            {"uid": user_id},
        )
        daily_count = exec_count_result.scalar() or 0
        if daily_count >= settings.task_executor_max_daily_executions:
            raise HTTPException(
                status_code=429,
                detail=f"Daily execution limit ({settings.task_executor_max_daily_executions}) reached",
            )

        # Generate execution_id NOW (not inside background task)
        execution_id = uuid4()

        # Atomically: create execution row + claim task with lease
        await db.execute(
            text("""
                INSERT INTO task_executions (id, task_id, user_id, status, started_at)
                VALUES (:eid, :tid, :uid, 'running', NOW())
            """),
            {"eid": execution_id, "tid": task_id, "uid": user_id},
        )
        await db.execute(
            text("""
                UPDATE scheduled_tasks
                SET is_running = TRUE,
                    current_execution_id = :eid,
                    running_worker_id = 'manual',
                    lease_expires_at = NOW() + make_interval(secs => :lease),
                    lease_heartbeat_at = NOW(),
                    cancellation_requested_at = NULL,
                    updated_at = NOW()
                WHERE id = :id
            """),
            {
                "eid": execution_id,
                "id": task_id,
                "lease": settings.task_executor_lease_seconds,
            },
        )
        # Transaction commits here — row lock released

    # Clear stale cancellation flag in snapshot so executor's early-cancel
    # check doesn't immediately bail on a freshly-requested manual run.
    task_dict["cancellation_requested_at"] = None

    async def _run_manual():
        try:
            from app.workers.task_executor import TaskExecutor

            executor = TaskExecutor()
            await executor.execute_task(
                task_dict, manual=True, pre_claimed_execution_id=execution_id
            )
        except Exception as e:
            logger.error(f"[TASKS] Manual run failed for task {task_id}: {e}")

    background_tasks.add_task(_run_manual)

    return {
        "task_id": str(task_id),
        "execution_id": str(execution_id),
        "status": "started",
        "message": "Task execution started",
    }


@router.post("/{task_id}/stop")
async def stop_task(
    task_id: UUID,
    user_id: str = Depends(get_user_id),
):
    """Set cancellation flag. Executor detects in heartbeat (~15s)."""
    async with get_db_session() as db:
        # Continuation gap semantics:
        # Between slices, _release_task sets is_running=FALSE but keeps
        # current_execution_id (and next_run_at=NOW() for immediate
        # re-queue).  During this brief window the task is not "running"
        # in the lease sense, but it IS logically in-flight.  The OR
        # clause below ensures stop_task still applies the cancellation
        # flag during that gap, so the next slice sees it on pickup.
        result = await db.execute(
            text("""
                UPDATE scheduled_tasks
                SET cancellation_requested_at = NOW(), updated_at = NOW()
                WHERE id = :id AND user_id = :uid
                  AND (
                    (is_running = TRUE AND (lease_expires_at IS NULL OR lease_expires_at > NOW()))
                    OR (is_running = FALSE AND current_execution_id IS NOT NULL)
                  )
                RETURNING id, name, current_execution_id
            """),
            {"id": task_id, "uid": user_id},
        )
        row = result.mappings().first()
        if not row:
            check = await db.execute(
                text(
                    "SELECT id FROM scheduled_tasks WHERE id = :id AND user_id = :uid"
                ),
                {"id": task_id, "uid": user_id},
            )
            if not check.mappings().first():
                raise HTTPException(status_code=404, detail="Task not found")
            return {
                "task_id": str(task_id),
                "execution_id": None,
                "status": "not_running",
                "message": "Task is not currently running",
            }

    return {
        "task_id": str(task_id),
        "execution_id": str(row["current_execution_id"])
        if row["current_execution_id"]
        else None,
        "status": "stop_requested",
        "message": f"Stop requested for '{row['name']}'. Will terminate within ~15 seconds.",
    }
