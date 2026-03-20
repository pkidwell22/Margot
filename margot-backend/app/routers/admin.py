"""Admin endpoints for monitoring and management."""

import asyncio
import logging
import os
import resource
import sys
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from collections import deque
from datetime import datetime
from typing import Deque, Dict, Any, Optional

from sqlalchemy import text

from app.config import settings
from app.database import get_db_session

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
# Context Launderer observability (CLO-005)
# ─────────────────────────────────────────────────────────────────────────────


@router.get("/launderer-stats")
async def get_launderer_stats():
    """Return context launderer process-lifetime metrics."""
    from app.services.context_launderer import get_context_launderer

    cl = get_context_launderer()
    metrics = cl.get_metrics()

    return {
        **metrics,
        "config": {
            "global_enabled": settings.context_launderer_enabled,
            "coordinator_enabled": settings.context_launderer_coordinator_enabled,
            "task_executor_enabled": settings.context_launderer_task_executor_enabled,
            "research_enabled": settings.context_launderer_research_enabled,
        },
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
