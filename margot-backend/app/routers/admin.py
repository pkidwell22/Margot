"""Admin endpoints for monitoring and management."""

import asyncio
import logging
import os
import resource
import sys
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from collections import deque
from datetime import datetime, date
from typing import Deque, Dict, Any, List, Optional

from pydantic import BaseModel, field_validator
from sqlalchemy import text

from app.config import settings
from app.database import get_db_session
from app.services.watch_evaluators import VALID_WATCH_TYPES

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])

# In-memory cache stats tracking (last 1000 requests)
# Shared across all endpoints for OpenRouter cache performance monitoring
cache_stats_history: Deque[Dict[str, Any]] = deque(maxlen=1000)

_reload_lock = asyncio.Lock()


# ─────────────────────────────────────────────────────────────────────────────
# Memory observability (Ticket 06)
# ─────────────────────────────────────────────────────────────────────────────


def _get_current_rss_mb() -> float:
    """Get current RSS in MB (platform-aware, no external deps)."""
    try:
        if sys.platform == "linux":
            with open("/proc/self/statm") as f:
                rss_pages = int(f.read().split()[1])
            return (rss_pages * os.sysconf("SC_PAGE_SIZE")) / (1024 * 1024)
        elif sys.platform == "darwin":
            import subprocess

            output = subprocess.check_output(
                ["ps", "-o", "rss=", "-p", str(os.getpid())],
                text=True,
            ).strip()
            return int(output) / 1024  # ps reports KB on macOS
    except Exception:
        pass
    return 0.0


@router.get("/memory-stats")
async def get_memory_stats():
    """Return runtime memory metrics for all bounded registries and caches."""
    from app.routers import light_research, specialized_research, uploads
    from app.services.deep_research_v2.main_orchestrator import get_main_orchestrator
    from app.utils.sse_helpers import (
        get_dropped_events_count,
        get_coalesced_events_count,
        get_queue_high_water_mark,
    )

    orchestrator = get_main_orchestrator()

    # Process memory (RSS)
    rusage = resource.getrusage(resource.RUSAGE_SELF)
    if sys.platform == "darwin":
        rss_mb = rusage.ru_maxrss / (1024 * 1024)  # macOS: bytes
    else:
        rss_mb = rusage.ru_maxrss / 1024  # Linux: KB

    # Context cache stats
    context_cache_stats = {}
    try:
        from app.services.context_manager import get_context_manager

        cm = get_context_manager()
        context_cache_stats = cm.get_cache_stats()
    except (ImportError, AttributeError):
        pass

    return {
        "process": {
            "current_rss_mb": round(_get_current_rss_mb(), 2),
            "peak_rss_mb": round(rss_mb, 2),
        },
        "registries": {
            "light_research": {
                "active_count": len(light_research.active_research),
            },
            "specialized_research": {
                "active_count": len(specialized_research.active_research),
            },
            "deep_research_v2": {
                "active_sessions": len(orchestrator.active_research),
                "event_buffer_sessions": len(orchestrator._event_buffers),
                "total_buffered_events": sum(
                    len(buf) for buf in orchestrator._event_buffers.values()
                ),
            },
            "uploads": {
                "file_count": len(uploads._file_storage),
            },
        },
        "queues": {
            "dropped_progress_events": get_dropped_events_count(),
            "coalesced_events": get_coalesced_events_count(),
            "high_water_mark": get_queue_high_water_mark(),
        },
        "caches": context_cache_stats,
        "timestamp": datetime.utcnow().isoformat(),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Admin auth dependency
# ─────────────────────────────────────────────────────────────────────────────


async def require_admin_key(x_admin_key: Optional[str] = Header(None)):
    """Validate X-Admin-Key header. Returns 401 for missing or invalid key."""
    if not settings.admin_api_key:
        raise HTTPException(
            status_code=401, detail="Admin API key not configured on server"
        )
    if not x_admin_key or x_admin_key != settings.admin_api_key:
        raise HTTPException(status_code=401, detail="Invalid or missing admin key")


# ─────────────────────────────────────────────────────────────────────────────
# Existing endpoints (no auth required — backward compat)
# ─────────────────────────────────────────────────────────────────────────────


@router.get("/cache-stats")
async def get_cache_stats():
    """
    DEPRECATED: Client-side caching removed in favor of OpenRouter's automatic caching.

    Returns:
        Deprecation notice
    """
    return {
        "deprecated": True,
        "message": "Client-side prompt caching has been removed. OpenRouter now handles caching automatically.",
        "details": "Use /api/admin/cache-performance endpoint (coming in Phase 3) for OpenRouter cache metrics",
        "automatic_caching": {
            "enabled": True,
            "provider": "OpenRouter",
            "ttl_seconds": 300,
            "description": "Grok 4.1 Fast uses automatic prompt caching with 5-minute TTL",
        },
    }


@router.get("/tool-metrics")
async def get_tool_metrics():
    """
    Get tool execution metrics for parallel vs sequential execution.

    Returns:
        Tool execution statistics including:
        - total_executions: Total number of tool execution batches
        - parallel_executions: Number of parallel executions
        - sequential_executions: Number of sequential executions
        - total_tools: Total number of individual tools executed
        - parallel_tools: Tools executed in parallel batches
        - sequential_tools: Tools executed sequentially
        - parallel_percentage: Percentage of executions that were parallel
        - avg_parallel_time: Average time for parallel execution
        - avg_sequential_time: Average time for sequential execution
        - total_parallel_time: Total time spent in parallel execution
        - total_sequential_time: Total time spent in sequential execution
        - time_saved_estimate: Estimated time saved by parallel execution
    """
    from app.routers.chat import tool_metrics

    return tool_metrics.get_stats()


@router.get("/context-stats")
async def get_context_stats():
    """
    Get context window management statistics across all conversations.

    Returns:
        Context management statistics including:
        - total_conversations: Total number of conversations tracked
        - total_tokens_saved: Cumulative tokens saved across all conversations
        - total_context_prunes: Total number of context pruning operations
        - avg_tokens_saved_per_conversation: Average tokens saved per conversation
        - conversations_with_pruning: Number of conversations that have been pruned
        - pruning_percentage: Percentage of conversations that needed pruning
    """
    async with get_db_session() as session:
        # Query aggregate stats from conversations table
        result = await session.execute(
            text("""
            SELECT
                COUNT(*) as total_conversations,
                COALESCE(SUM(tokens_saved), 0) as total_tokens_saved,
                COALESCE(SUM(context_pruned_count), 0) as total_context_prunes,
                COALESCE(AVG(tokens_saved), 0) as avg_tokens_saved_per_conversation,
                COUNT(*) FILTER (WHERE context_pruned_count > 0) as conversations_with_pruning
            FROM conversations
            """)
        )
        row = result.fetchone()

        total_conversations = row[0] or 0
        total_tokens_saved = row[1] or 0
        total_context_prunes = row[2] or 0
        avg_tokens_saved = float(row[3] or 0)
        conversations_with_pruning = row[4] or 0

        pruning_percentage = (
            (conversations_with_pruning / total_conversations * 100)
            if total_conversations > 0
            else 0
        )

        return {
            "total_conversations": total_conversations,
            "total_tokens_saved": total_tokens_saved,
            "total_context_prunes": total_context_prunes,
            "avg_tokens_saved_per_conversation": round(avg_tokens_saved, 2),
            "conversations_with_pruning": conversations_with_pruning,
            "pruning_percentage": round(pruning_percentage, 2),
        }


@router.get("/cache-performance")
async def get_cache_performance():
    """
    Get OpenRouter prompt caching performance statistics.

    Returns:
        Cache performance metrics from OpenRouter API responses including:
        - total_requests: Total number of requests tracked
        - requests_with_cache_hits: Number of requests that had cache hits
        - cache_hit_request_rate: Percentage of requests with cache hits
        - total_prompt_tokens: Total prompt tokens processed
        - total_cached_tokens: Total tokens served from cache
        - overall_cache_hit_rate: Overall cache hit rate percentage
        - avg_cache_hit_rate: Average cache hit rate across all requests
        - last_10_requests: Recent request details
    """
    if not cache_stats_history:
        return {
            "error": "No cache stats available yet",
            "message": "Cache performance tracking is active but no requests have been processed",
            "total_requests": 0,
        }

    # Calculate aggregate statistics
    total_requests = len(cache_stats_history)
    total_prompt_tokens = sum(s.get("prompt_tokens", 0) for s in cache_stats_history)
    total_cached_tokens = sum(s.get("cached_tokens", 0) for s in cache_stats_history)
    requests_with_cache = sum(
        1 for s in cache_stats_history if s.get("cached_tokens", 0) > 0
    )

    overall_cache_hit_rate = (
        (total_cached_tokens / max(total_prompt_tokens, 1)) * 100
        if total_prompt_tokens > 0
        else 0
    )

    avg_cache_hit_rate = (
        sum(s.get("cache_hit_rate", 0) for s in cache_stats_history) / total_requests
        if total_requests > 0
        else 0
    )

    return {
        "period": "last_1000_requests",
        "total_requests": total_requests,
        "requests_with_cache_hits": requests_with_cache,
        "cache_hit_request_rate": round(
            (requests_with_cache / total_requests) * 100, 2
        ),
        "total_prompt_tokens": total_prompt_tokens,
        "total_cached_tokens": total_cached_tokens,
        "overall_cache_hit_rate": round(overall_cache_hit_rate, 2),
        "avg_cache_hit_rate": round(avg_cache_hit_rate, 2),
        "last_10_requests": list(cache_stats_history)[-10:],
    }


# ─────────────────────────────────────────────────────────────────────────────
# Prompt management endpoints (auth required)
# ─────────────────────────────────────────────────────────────────────────────


@router.post("/reload-prompt", dependencies=[Depends(require_admin_key)])
async def reload_prompt():
    """Force-reload coordinator system prompt from disk. Atomic swap."""
    async with _reload_lock:
        from app.services.coordinator_prompts import (
            reload_base_prompt,
            get_registered_sections,
        )
        from app.routers import chat as chat_module

        old_len = len(chat_module.SYSTEM_PROMPT)
        try:
            new_prompt = reload_base_prompt()
        except Exception as e:
            logger.error(f"Prompt reload failed: {e}")
            return JSONResponse(
                status_code=500,
                content={
                    "status": "error",
                    "detail": str(e),
                    "prompt_length": old_len,
                },
            )
        chat_module.SYSTEM_PROMPT = new_prompt

        return {
            "status": "reloaded",
            "old_length": old_len,
            "new_length": len(new_prompt),
            "sections": get_registered_sections(),
        }


@router.get("/prompt-sections", dependencies=[Depends(require_admin_key)])
async def get_prompt_sections():
    """List registered prompt sections and current prompt length."""
    from app.services.coordinator_prompts import get_registered_sections
    from app.routers import chat as chat_module

    return {
        "sections": get_registered_sections(),
        "prompt_length": len(chat_module.SYSTEM_PROMPT),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Heartbeat admin endpoints (auth required)
# ─────────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────────
# Dry-run model + helpers
# ─────────────────────────────────────────────────────────────────────────────

VALID_SCHEDULE_SLOTS_HB = {"09:00", "12:00", "17:00", "21:00"}


class DryRunRequest(BaseModel):
    simulate_time_et: Optional[str] = None
    slot: Optional[str] = None
    watch_ids: Optional[List[str]] = None
    allow_notifications: bool = False
    force_notifications: bool = False

    @field_validator("slot")
    @classmethod
    def validate_slot(cls, v):
        if v is not None and v not in VALID_SCHEDULE_SLOTS_HB:
            raise ValueError(
                f"Invalid slot '{v}'. Must be one of: {', '.join(sorted(VALID_SCHEDULE_SLOTS_HB))}"
            )
        return v


def evaluate_alerts(health: dict) -> list:
    """Pure function: evaluate alert conditions from health dict."""
    alerts = []

    cf = health.get("consecutive_failures")
    if cf is not None:
        if cf >= 4:
            alerts.append(
                {
                    "condition": "consecutive_failures",
                    "severity": "critical",
                    "message": f"{cf} consecutive failures",
                    "value": cf,
                }
            )
        elif cf >= 2:
            alerts.append(
                {
                    "condition": "consecutive_failures",
                    "severity": "warning",
                    "message": f"{cf} consecutive failures",
                    "value": cf,
                }
            )

    t24 = health.get("timeouts_last_24h")
    if t24 is not None and t24 >= 3:
        alerts.append(
            {
                "condition": "timeouts_last_24h",
                "severity": "warning",
                "message": f"{t24} timeouts in last 24h",
                "value": t24,
            }
        )

    last_success = health.get("last_success_at")
    if last_success is None:
        alerts.append(
            {
                "condition": "no_success_24h",
                "severity": "critical",
                "message": "No successful heartbeat recorded",
                "value": None,
            }
        )
    elif isinstance(last_success, datetime):
        from datetime import timezone

        age = datetime.now(timezone.utc) - (
            last_success.replace(tzinfo=timezone.utc)
            if last_success.tzinfo is None
            else last_success
        )
        if age.total_seconds() > 86400:
            alerts.append(
                {
                    "condition": "no_success_24h",
                    "severity": "critical",
                    "message": "No successful heartbeat in 24h",
                    "value": last_success.isoformat(),
                }
            )

    n24 = health.get("notifications_last_24h")
    if n24 is not None and n24 >= 15:
        alerts.append(
            {
                "condition": "notification_surge",
                "severity": "warning",
                "message": f"{n24} notifications in last 24h",
                "value": n24,
            }
        )

    stale = health.get("stale_running_count")
    if stale is not None and stale >= 1:
        alerts.append(
            {
                "condition": "stale_running",
                "severity": "warning",
                "message": f"{stale} stale running slot(s)",
                "value": stale,
            }
        )

    return alerts


@router.get("/heartbeat/status", dependencies=[Depends(require_admin_key)])
async def get_heartbeat_status():
    """Get heartbeat service status and recent execution history."""
    from app.services.heartbeat_service import (
        get_heartbeat_service,
        HEARTBEAT_SCHEDULE,
        QUIET_START,
        QUIET_END,
    )
    from zoneinfo import ZoneInfo

    svc = get_heartbeat_service()
    today_et = datetime.now(ZoneInfo("America/New_York")).date()

    # Fetch today's slots
    slots_today = []
    try:
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT scheduled_time, status
                    FROM heartbeat_log
                    WHERE scheduled_date_et = :today
                    ORDER BY scheduled_time
                """),
                {"today": today_et},
            )
            slots_today = [
                {"time": row[0], "status": row[1]} for row in result.fetchall()
            ]
    except Exception as e:
        logger.warning("[HEARTBEAT] Failed to fetch today's slots: %s", e)

    # Fetch recent executions
    recent = []
    try:
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT scheduled_date_et, scheduled_time, status,
                           notifications_sent, tool_calls_made, duration_ms,
                           executed_at
                    FROM heartbeat_log
                    ORDER BY created_at DESC
                    LIMIT 10
                """),
            )
            for row in result.fetchall():
                recent.append(
                    {
                        "date": str(row[0]),
                        "time": row[1],
                        "status": row[2],
                        "notifications_sent": row[3],
                        "tool_calls_made": row[4],
                        "duration_ms": row[5],
                        "executed_at": row[6].isoformat() if row[6] else None,
                    }
                )
    except Exception as e:
        logger.warning("[HEARTBEAT] Failed to fetch recent executions: %s", e)

    # ── Health queries ──────────────────────────────────────────────────
    from app.services.heartbeat_service import (
        HEARTBEAT_TIMEOUT_SECONDS,
        get_heartbeat_metrics,
    )

    health = {
        "last_success_at": None,
        "consecutive_failures": None,
        "timeouts_last_24h": None,
        "notifications_last_24h": None,
        "stale_running_count": None,
    }
    health_query_errors: list[str] = []

    try:
        async with get_db_session() as db:
            # 1. last_success_at
            try:
                r1 = await db.execute(
                    text("""
                    SELECT MAX(executed_at) FROM heartbeat_log
                    WHERE status IN ('ok', 'notified')
                """)
                )
                health["last_success_at"] = r1.scalar()
            except Exception as e:
                health_query_errors.append(f"last_success_at: {e}")
                logger.warning("[HEARTBEAT] Health query last_success_at failed: %s", e)

            # 2. consecutive_failures
            try:
                r2 = await db.execute(
                    text("""
                    SELECT status FROM heartbeat_log
                    WHERE status NOT LIKE 'skipped_%%'
                    ORDER BY executed_at DESC NULLS LAST
                    LIMIT 50
                """)
                )
                consecutive_failures = 0
                for row in r2.fetchall():
                    if row[0] in ("ok", "notified"):
                        break
                    consecutive_failures += 1
                health["consecutive_failures"] = consecutive_failures
            except Exception as e:
                health_query_errors.append(f"consecutive_failures: {e}")
                logger.warning(
                    "[HEARTBEAT] Health query consecutive_failures failed: %s", e
                )

            # 3. timeouts_last_24h
            try:
                r3 = await db.execute(
                    text("""
                    SELECT COUNT(*) FROM heartbeat_log
                    WHERE status = 'timeout' AND executed_at > NOW() - INTERVAL '24 hours'
                """)
                )
                health["timeouts_last_24h"] = r3.scalar()
            except Exception as e:
                health_query_errors.append(f"timeouts_last_24h: {e}")
                logger.warning(
                    "[HEARTBEAT] Health query timeouts_last_24h failed: %s", e
                )

            # 4. notifications_last_24h
            try:
                r4 = await db.execute(
                    text("""
                    SELECT COALESCE(SUM(notifications_sent), 0) FROM heartbeat_log
                    WHERE executed_at > NOW() - INTERVAL '24 hours'
                """)
                )
                health["notifications_last_24h"] = r4.scalar()
            except Exception as e:
                health_query_errors.append(f"notifications_last_24h: {e}")
                logger.warning(
                    "[HEARTBEAT] Health query notifications_last_24h failed: %s", e
                )

            # 5. stale_running_count
            try:
                stale_threshold = HEARTBEAT_TIMEOUT_SECONDS + 120
                r5 = await db.execute(
                    text("""
                    SELECT COUNT(*) FROM heartbeat_log
                    WHERE status = 'running'
                      AND COALESCE(started_at, claimed_at) < NOW() - make_interval(secs => :threshold)
                """),
                    {"threshold": stale_threshold},
                )
                health["stale_running_count"] = r5.scalar()
            except Exception as e:
                health_query_errors.append(f"stale_running_count: {e}")
                logger.warning(
                    "[HEARTBEAT] Health query stale_running_count failed: %s", e
                )
    except Exception as e:
        health_query_errors.append(f"db_session: {e}")
        logger.warning(
            "[HEARTBEAT] Failed to open DB session for health queries: %s", e
        )

    # Evaluate alerts BEFORE serializing datetimes (evaluate_alerts needs datetime objects)
    alerts = evaluate_alerts(health)
    for alert in alerts:
        logger.warning(
            "[HEARTBEAT][ALERT] %s (%s): %s",
            alert["condition"],
            alert["severity"],
            alert["message"],
        )

    metrics = get_heartbeat_metrics().snapshot()

    # Serialize last_success_at for JSON response (after alert evaluation)
    if isinstance(health["last_success_at"], datetime):
        health["last_success_at"] = health["last_success_at"].isoformat()

    return {
        "running": svc.running,
        "enabled": settings.heartbeat_enabled,
        "instance_id": svc.instance_id,
        "schedule": HEARTBEAT_SCHEDULE,
        "quiet_hours": f"{QUIET_START:02d}:00-{QUIET_END:02d}:00 ET",
        "slots_today": slots_today,
        "recent_executions": recent,
        "health": health,
        "health_query_errors": health_query_errors,
        "alerts": alerts,
        "metrics": metrics,
    }


@router.post("/heartbeat/trigger", dependencies=[Depends(require_admin_key)])
async def trigger_heartbeat():
    """Manually trigger a heartbeat execution for the nearest scheduled slot. Development only."""
    if settings.environment == "production":
        raise HTTPException(
            status_code=403, detail="Manual trigger is disabled in production"
        )
    if not settings.heartbeat_enabled:
        raise HTTPException(status_code=403, detail="Heartbeat service is disabled")

    from app.services.heartbeat_service import (
        get_heartbeat_service,
        HEARTBEAT_SCHEDULE,
    )
    from zoneinfo import ZoneInfo

    svc = get_heartbeat_service()
    if not svc.running:
        raise HTTPException(status_code=503, detail="Heartbeat service is not running")

    now = datetime.now(ZoneInfo("America/New_York"))

    # Find nearest scheduled time
    nearest = min(
        HEARTBEAT_SCHEDULE,
        key=lambda t: abs(
            (
                now
                - now.replace(
                    hour=int(t.split(":")[0]),
                    minute=int(t.split(":")[1]),
                    second=0,
                    microsecond=0,
                )
            ).total_seconds()
        ),
    )

    await svc._execute_heartbeat(now.date(), nearest, now)

    return {
        "triggered": True,
        "slot": f"{now.date()}/{nearest}",
        "instance_id": svc.instance_id,
    }


@router.post("/heartbeat/dry-run", dependencies=[Depends(require_admin_key)])
async def heartbeat_dry_run(body: DryRunRequest):
    """Run a heartbeat dry-run: same pipeline, no DB writes, optional notification blocking."""
    from app.services.heartbeat_service import get_heartbeat_service

    # Production safety gate
    if body.allow_notifications and settings.environment == "production":
        if not body.force_notifications:
            raise HTTPException(
                status_code=400,
                detail="allow_notifications=true requires force_notifications=true in production",
            )

    svc = get_heartbeat_service()
    result = await svc.execute_dry_run(body.model_dump())
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Watch admin endpoints (HB-03)
# ─────────────────────────────────────────────────────────────────────────────

VALID_SCHEDULE_SLOTS = {"09:00", "12:00", "17:00", "21:00"}


class WatchCreate(BaseModel):
    name: str
    watch_type: str
    schedule_slots: List[str] = ["09:00", "12:00", "17:00", "21:00"]
    target: dict
    threshold_numeric: Optional[float] = None
    threshold_text: Optional[str] = None
    currency: Optional[str] = None
    skill_name: Optional[str] = None
    cooldown_minutes: int = 720
    hysteresis_pct: float = 0
    prompt_override: Optional[str] = None
    # LOBSTER-07: flexible scheduling
    schedule_mode: str = "slot"
    interval_minutes: Optional[int] = None
    cron_expression: Optional[str] = None

    @field_validator("watch_type")
    @classmethod
    def validate_watch_type(cls, v: str) -> str:
        if v not in VALID_WATCH_TYPES:
            raise ValueError(
                f"watch_type must be one of: {', '.join(sorted(VALID_WATCH_TYPES))}"
            )
        return v

    @field_validator("schedule_mode")
    @classmethod
    def validate_schedule_mode(cls, v: str) -> str:
        valid = {"slot", "interval", "cron"}
        if v not in valid:
            raise ValueError(
                f"schedule_mode must be one of: {', '.join(sorted(valid))}"
            )
        return v

    @field_validator("schedule_slots")
    @classmethod
    def validate_schedule_slots(cls, v: List[str]) -> List[str]:
        for slot in v:
            if slot not in VALID_SCHEDULE_SLOTS:
                raise ValueError(
                    f"Invalid schedule slot '{slot}'. Must be one of: {', '.join(sorted(VALID_SCHEDULE_SLOTS))}"
                )
        return v

    @field_validator("cooldown_minutes")
    @classmethod
    def validate_cooldown(cls, v: int) -> int:
        if v < 0:
            raise ValueError("cooldown_minutes must be >= 0")
        return v

    @field_validator("hysteresis_pct")
    @classmethod
    def validate_hysteresis(cls, v: float) -> float:
        if v < 0:
            raise ValueError("hysteresis_pct must be >= 0")
        return v

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if len(v) > 120:
            raise ValueError("name must be 120 characters or fewer")
        return v

    @field_validator("target")
    @classmethod
    def validate_target(cls, v: dict, info) -> dict:
        # Target validation depends on watch_type, handled at endpoint level
        return v


class WatchUpdate(BaseModel):
    name: Optional[str] = None
    enabled: Optional[bool] = None
    watch_type: Optional[str] = None
    schedule_slots: Optional[List[str]] = None
    target: Optional[dict] = None
    threshold_numeric: Optional[float] = None
    threshold_text: Optional[str] = None
    currency: Optional[str] = None
    skill_name: Optional[str] = None
    cooldown_minutes: Optional[int] = None
    hysteresis_pct: Optional[float] = None
    prompt_override: Optional[str] = None
    # LOBSTER-07: flexible scheduling
    schedule_mode: Optional[str] = None
    interval_minutes: Optional[int] = None
    cron_expression: Optional[str] = None

    @field_validator("watch_type")
    @classmethod
    def validate_watch_type(cls, v):
        if v is not None and v not in VALID_WATCH_TYPES:
            raise ValueError(
                f"watch_type must be one of: {', '.join(sorted(VALID_WATCH_TYPES))}"
            )
        return v

    @field_validator("schedule_slots")
    @classmethod
    def validate_schedule_slots(cls, v):
        if v is not None:
            for slot in v:
                if slot not in VALID_SCHEDULE_SLOTS:
                    raise ValueError(
                        f"Invalid schedule slot '{slot}'. Must be one of: {', '.join(sorted(VALID_SCHEDULE_SLOTS))}"
                    )
        return v

    @field_validator("cooldown_minutes")
    @classmethod
    def validate_cooldown(cls, v):
        if v is not None and v < 0:
            raise ValueError("cooldown_minutes must be >= 0")
        return v

    @field_validator("hysteresis_pct")
    @classmethod
    def validate_hysteresis(cls, v):
        if v is not None and v < 0:
            raise ValueError("hysteresis_pct must be >= 0")
        return v


def _validate_target_for_type(watch_type: str, target: dict):
    """Validate target contents match watch_type requirements."""
    if watch_type in ("price_below", "price_above") and "query" not in target:
        raise HTTPException(
            status_code=422,
            detail="target must contain 'query' for price watch types",
        )
    if watch_type == "metric_drop_pct" and "metric" not in target:
        raise HTTPException(
            status_code=422,
            detail="target must contain 'metric' for metric_drop_pct watch type",
        )
    if watch_type == "custom" and "tool_name" not in target:
        raise HTTPException(
            status_code=422,
            detail="target must contain 'tool_name' for custom watch type",
        )
    if watch_type in ("uptime_check", "content_change") and "url" not in target:
        raise HTTPException(
            status_code=422,
            detail=f"target must contain 'url' for {watch_type} watch type",
        )
    if watch_type == "github_pr_stale":
        if "owner" not in target or "repo" not in target:
            raise HTTPException(
                status_code=422,
                detail="target must contain 'owner' and 'repo' for github_pr_stale watch type",
            )


def _validate_threshold_for_type(watch_type: str, threshold_numeric):
    """Ensure threshold_numeric is set for types that require it."""
    if watch_type in ("price_below", "price_above", "metric_drop_pct"):
        if threshold_numeric is None:
            raise HTTPException(
                status_code=422,
                detail=f"threshold_numeric is required for {watch_type} watch type",
            )


@router.get("/heartbeat/watches", dependencies=[Depends(require_admin_key)])
async def list_watches():
    """List all watches with their current state."""
    from app.services.watch_registry import list_watches as _list_watches

    user_id = settings.heartbeat_user_id
    watches = await _list_watches(user_id)
    return {"watches": watches}


@router.post(
    "/heartbeat/watches",
    dependencies=[Depends(require_admin_key)],
    status_code=201,
)
async def create_watch(body: WatchCreate):
    """Create a new watch."""
    from app.services.watch_registry import create_watch as _create_watch

    _validate_threshold_for_type(body.watch_type, body.threshold_numeric)
    _validate_target_for_type(body.watch_type, body.target)

    user_id = settings.heartbeat_user_id
    watch = await _create_watch(body.model_dump(exclude_none=False), user_id)
    return watch


@router.patch(
    "/heartbeat/watches/{watch_id}",
    dependencies=[Depends(require_admin_key)],
)
async def update_watch(watch_id: str, body: WatchUpdate):
    """Partially update a watch."""
    from app.services.watch_registry import (
        get_watch as _get_watch,
        update_watch as _update_watch,
    )

    updates = body.model_dump(exclude_none=True)
    user_id = settings.heartbeat_user_id

    # Validate merged state whenever any type-dependent field changes.
    # This prevents invalid configs when target/threshold is patched without watch_type.
    if any(k in updates for k in ("watch_type", "target", "threshold_numeric")):
        existing = await _get_watch(watch_id, user_id)
        if existing is None:
            raise HTTPException(status_code=404, detail="Watch not found")

        new_type = updates.get("watch_type", existing["watch_type"])
        merged_target = updates.get("target", existing.get("target"))
        merged_threshold = updates.get(
            "threshold_numeric", existing.get("threshold_numeric")
        )
        # Convert stringified Decimal back if coming from DB
        if isinstance(merged_threshold, str):
            try:
                merged_threshold = float(merged_threshold)
            except (ValueError, TypeError):
                merged_threshold = None

        _validate_target_for_type(new_type, merged_target)
        _validate_threshold_for_type(new_type, merged_threshold)

    result = await _update_watch(watch_id, user_id, updates)
    if result is None:
        raise HTTPException(status_code=404, detail="Watch not found")
    return result


@router.delete(
    "/heartbeat/watches/{watch_id}",
    dependencies=[Depends(require_admin_key)],
)
async def delete_watch(watch_id: str):
    """Delete a watch (cascades to state and events)."""
    from app.services.watch_registry import delete_watch as _delete_watch

    user_id = settings.heartbeat_user_id
    deleted = await _delete_watch(watch_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Watch not found")
    return {"deleted": True}


@router.post(
    "/heartbeat/watches/{watch_id}/acknowledge",
    dependencies=[Depends(require_admin_key)],
)
async def acknowledge_watch(watch_id: str):
    """Acknowledge a triggered watch alert."""
    from app.services.watch_registry import acknowledge_watch as _acknowledge_watch

    user_id = settings.heartbeat_user_id
    acknowledged = await _acknowledge_watch(watch_id, user_id)
    if not acknowledged:
        raise HTTPException(status_code=404, detail="Watch not found or not triggered")
    return {"acknowledged": True}


@router.post(
    "/heartbeat/watches/{watch_id}/resolve",
    dependencies=[Depends(require_admin_key)],
)
async def resolve_watch(watch_id: str):
    """Resolve an acknowledged watch alert and re-enable notifications."""
    from app.services.watch_registry import resolve_watch as _resolve_watch

    user_id = settings.heartbeat_user_id
    resolved = await _resolve_watch(watch_id, user_id)
    if not resolved:
        raise HTTPException(
            status_code=404, detail="Watch not found or not acknowledged"
        )
    return {"resolved": True}


@router.post(
    "/heartbeat/watches/{watch_id}/test",
    dependencies=[Depends(require_admin_key)],
)
async def test_watch(watch_id: str):
    """Dry-run a watch evaluation without persisting state or sending notifications."""
    from app.services.watch_registry import evaluate_watch_dry_run

    user_id = settings.heartbeat_user_id
    result = await evaluate_watch_dry_run(watch_id, user_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Watch not found")
    return result
