# Claude Code Implementation Notes (Memory Optimization)

This file captures common failure modes and implementation defaults for the memory optimization sprint.

---

## High-Risk Ambiguities to Resolve Up Front

1. **Do not break terminal events in SSE paths**
   - Backpressure logic may drop progress events, but must never drop terminal completion/error signals.

2. **Deep Research V2 has two memory structures to clean**
   - `active_research` and `_event_buffers` must be cleaned together.
   - Cleaning only one still leaks memory.

3. **Eviction must preserve active work**
   - Never evict in-progress sessions.
   - Evict oldest completed/error/cancelled first.

4. **Bounded queues can deadlock if implemented incorrectly**
   - Do not block forever on `put()` for non-critical progress events.
   - Use `put_nowait()` with coalescing/drop policy where appropriate.

5. **Singleton migration must keep testability**
   - Keep constructor injection paths so tests can provide mocks.

---

## Recommended Defaults (if not explicitly specified)

- Registry TTL: 24 hours
- Registry max entries: 500 sessions per map
- Upload metadata max entries: 2000
- Deep V2 buffered events per session: 200
- SSE queue maxsize: 200
- Context token cache max entries: 20,000

Tune after soak results, but start with explicit limits.

---

## Backward Compatibility Rules

- Keep all existing endpoint routes and response contracts.
- Keep research/report quality unchanged.
- Keep feature toggles and model usage unchanged.
- Any new admin metrics endpoints must be additive.

---

## Data Safety Rules

- Cleanup should prefer metadata/state eviction over destructive data deletion.
- For uploads, metadata eviction should not silently break active requests.
- Avoid deleting DB-backed records in this sprint unless explicitly required.

---

## Suggested Implementation Order

1. Ticket 01 (registry bounds)
2. Ticket 02 (Deep V2 lifecycle cleanup)
3. Ticket 03 (queue backpressure)
4. Ticket 04 (LLM singleton consolidation)
5. Ticket 05 (context cache bounds)
6. Ticket 06 (observability + soak)

---

## PR Review Checklist

- [ ] All process-global registries have explicit size/TTL bounds.
- [ ] Deep V2 cleanup removes both session state and buffered events.
- [ ] SSE queue behavior is bounded and terminal-event safe.
- [ ] LLM singleton migration preserves dependency injection paths.
- [ ] New memory metrics are exposed and verified.
- [ ] Soak runbook has before/after memory outputs.
