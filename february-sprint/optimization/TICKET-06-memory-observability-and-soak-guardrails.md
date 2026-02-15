# TICKET-06: Memory Observability + Soak Guardrails

**Priority**: High  
**Effort**: 120 minutes  
**Risk**: Medium  
**Status**: Ready for Implementation

---

## Overview

Add operational metrics and a repeatable soak validation flow to prove memory improvements and catch regressions early.

---

## Required Metrics

Expose (admin/debug endpoint is fine) at minimum:

1. Process memory:
   - RSS MB
   - optional Python heap snapshot summary
2. Registry sizes:
   - light research `active_research`
   - specialized research `active_research`
   - deep research `active_research`
   - deep research `_event_buffers` session count and total buffered events
   - uploads `_file_storage`
3. Queue health:
   - high-water marks
   - dropped/coalesced progress event counters
4. Cache health:
   - context token cache size and hit/miss counters (if implemented in Ticket-05)

---

## Required Changes

1. Add a central memory stats helper service or module (preferred) to avoid duplicating logic.
2. Add admin endpoint(s), for example under `/api/admin`:
   - `/memory-stats`
   - optionally `/memory-stats/reset` for test environments.
3. Add structured logging during cleanup/cap events for auditability.
4. Add soak test runbook doc in this folder with before/after template.

---

## Soak Validation Target

Demonstrate stable memory under mixed workload:

- 50 standard chat completions,
- 10 light research runs,
- 5 deep research runs,
- 30 file uploads/list/get cycles,
- repeated SSE connect/disconnect cycles.

Success: registry and queue sizes return near baseline after workload settles; RSS plateaus instead of climbing continuously.

---

## Acceptance Criteria

- [ ] Memory stats endpoint returns all required counters/gauges.
- [ ] Soak runbook exists and is executable.
- [ ] Before/after memory profile shows clear improvement.
- [ ] No feature regressions.
