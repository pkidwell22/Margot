"""Admin endpoints for monitoring and management."""
from fastapi import APIRouter
from collections import deque
from datetime import datetime
from typing import Deque, Dict, Any

router = APIRouter(prefix="/admin", tags=["admin"])

# In-memory cache stats tracking (last 1000 requests)
# Shared across all endpoints for OpenRouter cache performance monitoring
cache_stats_history: Deque[Dict[str, Any]] = deque(maxlen=1000)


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
            "description": "Grok 4.1 Fast uses automatic prompt caching with 5-minute TTL"
        }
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
    from app.database import get_async_session

    async with get_async_session() as session:
        # Query aggregate stats from conversations table
        result = await session.execute(
            """
            SELECT
                COUNT(*) as total_conversations,
                COALESCE(SUM(tokens_saved), 0) as total_tokens_saved,
                COALESCE(SUM(context_pruned_count), 0) as total_context_prunes,
                COALESCE(AVG(tokens_saved), 0) as avg_tokens_saved_per_conversation,
                COUNT(*) FILTER (WHERE context_pruned_count > 0) as conversations_with_pruning
            FROM conversations
            """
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
    requests_with_cache = sum(1 for s in cache_stats_history if s.get("cached_tokens", 0) > 0)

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
        "cache_hit_request_rate": round((requests_with_cache / total_requests) * 100, 2),
        "total_prompt_tokens": total_prompt_tokens,
        "total_cached_tokens": total_cached_tokens,
        "overall_cache_hit_rate": round(overall_cache_hit_rate, 2),
        "avg_cache_hit_rate": round(avg_cache_hit_rate, 2),
        "last_10_requests": list(cache_stats_history)[-10:],
    }
