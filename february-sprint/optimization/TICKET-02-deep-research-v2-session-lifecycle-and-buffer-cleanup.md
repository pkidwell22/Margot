# TICKET-02: Deep Research V2 Session Lifecycle + Buffer Cleanup

**Priority**: High  
**Effort**: 120 minutes  
**Risk**: High (stream/event lifecycle)  
**Status**: Ready for Implementation

---

## Overview

Fix Deep Research V2 memory retention by enforcing session lifecycle cleanup and bounding event buffering.

---

## Problem Evidence

- Sessions held indefinitely in process memory:
  - `margot-backend/app/services/deep_research_v2/main_orchestrator.py` (`active_research`)
- Event buffers held indefinitely for sessions without SSE consumers:
  - `margot-backend/app/services/deep_research_v2/main_orchestrator.py` (`_event_buffers`)
- Cleanup method exists but is not invoked and only removes `active_research` entries.

---

## Required Changes

1. Update `MainOrchestrator.cleanup_old_sessions()` to remove:
   - stale `active_research` entries,
   - matching `_event_buffers` entries.
2. Add retention policy for Deep Research sessions:
   - keep active sessions,
   - evict completed/error sessions older than TTL.
3. Add max buffered events per `research_id` in `_event_buffers`.
   - Keep latest N events.
   - Prefer preserving terminal events (`deep_v2_complete`, `deep_v2_error`).
4. Wire cleanup invocation from runtime paths:
   - at safe points in start/continue/status/report calls,
   - and optionally from app lifespan periodic task if already acceptable.
5. Ensure explicit session removal on terminal lifecycle when appropriate.

---

## Non-Goals

- Do not remove Deep Research V2 features.
- Do not remove event buffering entirely.

---

## Acceptance Criteria

- [ ] Deep Research V2 session map and event buffer are both bounded by policy.
- [ ] No orphaned `_event_buffers` entries remain after session expiry.
- [ ] SSE clients still receive expected startup/terminal events.
- [ ] Existing API contracts remain unchanged.
- [ ] Added tests for session cleanup and buffered-event cap behavior.

---

## Suggested Test Focus

- Start multiple sessions without connecting SSE; verify event buffers capped.
- Complete sessions, advance clock or simulate stale age, verify cleanup removes both maps.
- Validate report/status endpoints still work for fresh sessions.

---

## Claude Code Pitfalls / Clarifications

- Do not clear buffers for active sessions still streaming.
- Keep terminal event delivery behavior deterministic.
- Avoid race conditions with concurrent stream attach + cleanup.
