# TICKET-03: SSE Queue Backpressure + Event Coalescing

**Priority**: High  
**Effort**: 90 minutes  
**Risk**: Medium (streaming behavior)  
**Status**: Ready for Implementation

---

## Overview

Prevent per-request memory spikes by bounding SSE event queues and coalescing low-priority progress events when consumers are slow.

---

## Problem Evidence

Unbounded queues currently used for streaming paths:

- `margot-backend/app/routers/light_research.py`
- `margot-backend/app/routers/specialized_research.py`
- `margot-backend/app/routers/deep_research_v2.py`
- `margot-backend/app/routers/chat.py` (light/deep research stream helpers)

---

## Required Changes

1. Replace unbounded `asyncio.Queue()` with `asyncio.Queue(maxsize=...)`.
2. Add queue-write strategy for progress events:
   - coalesce or drop stale progress updates under pressure,
   - never drop terminal events (`complete`, `error`, `[DONE]`).
3. Add counters/metrics for:
   - dropped progress events,
   - coalesced events,
   - queue high-water marks.
4. Keep event order deterministic for terminal and critical events.

---

## Suggested Defaults

- Research progress queue maxsize: 200
- Chat internal research queue maxsize: 200
- Keepalive behavior unchanged

---

## Acceptance Criteria

- [ ] No unbounded queue growth in SSE paths.
- [ ] Slow clients no longer cause unbounded memory growth.
- [ ] Terminal events always delivered.
- [ ] Frontend still shows usable progress updates.
- [ ] Added tests for backpressure behavior.

---

## Validation Scenarios

- Simulate producer faster than consumer and verify bounded queue size.
- Validate complete/error events still emitted even when queue is full.
- Verify no regression in existing SSE endpoint behavior.
