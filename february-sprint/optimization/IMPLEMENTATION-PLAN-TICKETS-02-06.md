# Implementation Plan: Tickets 02-06

**Status**: All implemented and tested.

## Summary of Changes

### Ticket 02: Deep Research V2 Session Lifecycle & Buffer Cleanup

**Files modified:**
- `app/config.py` - Added `deep_v2_registry_max_entries`, `deep_v2_registry_ttl_hours`, `deep_v2_max_buffered_events`
- `app/services/deep_research_v2/main_orchestrator.py` - Rewrote `cleanup_old_sessions()`, added `_is_terminal()`, `_cap_event_buffer()`, `_run_maintenance()`; set `completed_at` on all error paths; wired maintenance into `start_research()`, `get_state()`, `get_final_report()`, and `_emit_event()`

**New files:**
- `tests/test_deep_v2_lifecycle.py` (7 tests)

**Key behaviors:**
- TTL prune: removes terminal sessions older than `deep_v2_registry_ttl_hours`
- Max-size enforce: evicts oldest terminal sessions when `active_research` exceeds `deep_v2_registry_max_entries`
- Orphan cleanup: removes event buffers with no matching session
- Buffer capping: trims per-session buffers to `deep_v2_max_buffered_events` (from the head, preserving terminal events at tail)
- Running sessions are never evicted

### Ticket 03: SSE Queue Backpressure & Event Coalescing

**Files modified:**
- `app/config.py` - Added `sse_queue_maxsize`
- `app/routers/deep_research_v2.py` - Bounded queue, `safe_queue_put`
- `app/routers/chat.py` - Bounded queues at two SSE locations
- `app/routers/light_research.py` - Bounded queue, `safe_queue_put` on all puts
- `app/routers/specialized_research.py` - Bounded queue, `safe_queue_put` on all puts

**New files:**
- `app/utils/sse_helpers.py` - `safe_queue_put()`, `get_dropped_events_count()`, `reset_dropped_events_count()`
- `tests/test_sse_backpressure.py` (5 tests)

**Key behaviors:**
- All SSE queues bounded at `sse_queue_maxsize` (default 200)
- Progress events dropped gracefully when queue is full
- Terminal events (complete, error) never dropped - evicts oldest non-terminal to make room
- Drop counter exposed for observability

### Ticket 04: LLMService Singleton Consolidation

**Files modified:**
- `app/services/conversation_service.py` - `LLMService()` -> `get_llm_service()`
- `app/services/memory/extractor.py` - `LLMService()` -> `get_llm_service()`
- `app/services/light_research/orchestrator_v2.py` - `LLMService()` -> `get_llm_service()`
- `app/services/coding_agent.py` - `LLMService()` -> `get_llm_service()`, added `llm_service` constructor param
- `app/services/llm_service.py` - Added debug log to `get_llm_service()`

**Key behaviors:**
- All 4 services default to the singleton `get_llm_service()`
- All accept injected `llm_service` for testing (DI preserved)
- No behavioral change to any endpoint

### Ticket 05: Context Token Cache Bounds

**Files modified:**
- `app/config.py` - Added `context_token_cache_maxsize`
- `app/services/context_manager.py` - Replaced `Dict[int, int]` with `_BoundedTokenCache` (OrderedDict-based LRU), added `get_cache_stats()` method

**New files:**
- `tests/test_context_cache_bounds.py` (8 tests)

**Key behaviors:**
- Per-message token cache bounded at `context_token_cache_maxsize` (default 20,000)
- LRU eviction: least-recently-used entries evicted when full
- Hit/miss counters for observability
- Token counting results unchanged

### Ticket 06: Memory Observability & Soak Guardrails

**Files modified:**
- `app/routers/admin.py` - Added `GET /api/admin/memory-stats` endpoint
- `app/main.py` - Added opt-in periodic maintenance task in lifespan
- `app/config.py` - Added `enable_periodic_maintenance`, `periodic_maintenance_interval_seconds`

**New files:**
- `tests/test_memory_observability.py` (2 tests)
- `february-sprint/optimization/SOAK-RUNBOOK.md`

**Key behaviors:**
- `/api/admin/memory-stats` returns RSS, all registry counts, queue stats, cache stats
- Periodic maintenance disabled by default (`enable_periodic_maintenance=false`)
- Platform-aware RSS calculation (macOS bytes vs Linux KB)

## Test Results

All 27 new tests pass + 5 existing registry pruning tests pass:

```
tests/test_deep_v2_lifecycle.py       - 7 passed
tests/test_sse_backpressure.py        - 5 passed
tests/test_context_cache_bounds.py    - 8 passed
tests/test_memory_observability.py    - 2 passed
tests/test_registry_pruning.py        - 5 passed (regression check)
```
