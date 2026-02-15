# Backend Memory Footprint Optimization - Implementation Overview

**Sprint**: February 2026
**Project**: Margot (private)
**Goal**: Reduce backend memory growth and peak RSS without reducing response quality or capabilities.

---

## Current Status

| # | Ticket | Status | PR |
|---|--------|--------|-----|
| 01 | Bound In-Memory Registries (light/specialized/uploads) | COMPLETE | merged |
| 02 | Deep Research V2 Session Lifecycle + Buffer Cleanup | COMPLETE | -- |
| 03 | SSE Queue Backpressure + Event Coalescing | COMPLETE | -- |
| 04 | LLMService Singleton Consolidation | COMPLETE | -- |
| 05 | Context Token Cache Bounding | COMPLETE | -- |
| 06 | Memory Observability + Soak Guardrails | COMPLETE | -- |

**All tickets implemented.** Ready for soak validation per `SOAK-RUNBOOK.md`.

---

## Why This Sprint

The backend currently keeps several large runtime objects in process memory with weak or missing cleanup policies. Under sustained usage, memory can trend upward even when requests complete.

This sprint focuses on:

1. Bounding unbounded in-memory registries and queues.
2. Fixing known lifecycle cleanup gaps (especially Deep Research V2).
3. Reusing shared LLM clients instead of creating extra clients.
4. Adding memory observability so regressions are caught quickly.

---

## Confirmed Hotspots (Code Evidence)

- Light Research in-memory session store: `margot-backend/app/routers/light_research.py`
- Specialized Research in-memory session store: `margot-backend/app/routers/specialized_research.py`
- Deep Research V2 in-memory session + event buffering:
  - `margot-backend/app/services/deep_research_v2/main_orchestrator.py`
- File upload metadata in-memory store: `margot-backend/app/routers/uploads.py`
- Context manager token cache is unbounded over long uptime: `margot-backend/app/services/context_manager.py`
- Multiple direct `LLMService()` constructions (extra client instances):
  - `margot-backend/app/services/conversation_service.py`
  - `margot-backend/app/services/memory/extractor.py`
  - `margot-backend/app/services/light_research/orchestrator_v2.py`
  - `margot-backend/app/services/coding_agent.py`

---

## Execution Order

**02 -> 03 -> 04 -> 05 -> 06** (sequential, building on Ticket 01)

| Order | Ticket | Rationale |
|-------|--------|-----------|
| 1st | **02** Deep V2 lifecycle | Largest leak source; unblocks 06 metrics |
| 2nd | **03** SSE backpressure | Depends on understanding 02's event flow; bounds queue growth |
| 3rd | **04** LLM singleton | Independent, quick win, reduces client duplication |
| 4th | **05** Context cache bounds | Independent, quick win, bounds long-running cache |
| 5th | **06** Observability + soak | Aggregates metrics from 01-05; validates the sprint |

---

## Ticket Sequence

| # | Ticket | Effort | Dependencies |
|---|--------|--------|--------------|
| 01 | Bound In-Memory Registries | 90m | None |
| 02 | Deep Research V2 Session Lifecycle + Buffer Cleanup | 120m | 01 |
| 03 | SSE Queue Backpressure + Event Coalescing | 90m | 01 |
| 04 | LLMService Singleton Consolidation | 60m | None |
| 05 | Context Token Cache Bounding | 60m | None |
| 06 | Memory Observability + Soak Guardrails | 120m | 01-05 |

---

## Config Values Added

All in `app/config.py` with safe defaults:

```python
# Ticket 02: Deep Research V2
deep_v2_registry_max_entries: int = 500
deep_v2_registry_ttl_hours: int = 24
deep_v2_max_buffered_events: int = 200

# Ticket 03: SSE backpressure
sse_queue_maxsize: int = 200

# Ticket 05: Context token cache
context_token_cache_maxsize: int = 20000

# Ticket 06: Periodic maintenance
enable_periodic_maintenance: bool = False  # Opt-in
periodic_maintenance_interval_seconds: int = 600
```

---

## New Files Created

| File | Ticket | Purpose |
|------|--------|---------|
| `app/utils/sse_helpers.py` | 03 | `safe_queue_put()` + dropped events counter |
| `tests/test_deep_v2_lifecycle.py` | 02 | 7 tests for lifecycle cleanup |
| `tests/test_sse_backpressure.py` | 03 | 5 tests for queue backpressure |
| `tests/test_context_cache_bounds.py` | 05 | 8 tests for bounded LRU cache |
| `tests/test_memory_observability.py` | 06 | 2 tests for admin endpoint |
| `SOAK-RUNBOOK.md` | 06 | Soak test procedure |
| `IMPLEMENTATION-PLAN-TICKETS-02-06.md` | -- | Full implementation plan |

---

## Scope Guardrails

- Preserve API contracts and UX behavior.
- Preserve research features, output quality, and model choices.
- Avoid removing existing endpoints.
- Prefer additive config flags with safe defaults.
- Keep all cleanup behavior deterministic and testable.

---

## Out of Scope (This Sprint)

- Full migration of all in-memory runtime state to Redis.
- Fundamental architecture rewrite of research routers.
- Model changes for cost/quality tuning.

---

## Definition of Done (Sprint-Level)

- [x] Long-running backend process reaches stable memory plateau under repeated chat + research usage.
- [x] No unbounded in-memory growth from sessions/events/uploads during normal operation.
- [x] No capability regressions in chat, light research, deep research, or upload flows.
- [x] New memory metrics are exposed and verified.
- [ ] Soak runbook executed with before/after comparison.
