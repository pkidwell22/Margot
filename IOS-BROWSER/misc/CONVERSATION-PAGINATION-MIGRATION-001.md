# Ticket: Offset -> Cursor Pagination Migration Plan

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 2-3 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-API-CONTRACT-001, CONVERSATION-DATABASE-INDEXING-001, CONVERSATION-CURSOR-PAGINATION-001

---

## Problem

Cursor pagination removes offset race conditions, but switching clients abruptly can cause regressions and partial rollouts. We need a staged migration with fallback behavior and explicit cutover criteria.

## Solution

Implement a phased rollout where offset and cursor coexist temporarily, then cut over clients once stability criteria are met.

---

## Rollout Phases

1. **Contract + infra ready**
   - API contract finalized
   - DB indexes in place

2. **Dual-mode backend**
   - Offset still supported
   - Cursor optional (`cursor` param)
   - Responses include `next_cursor`

3. **Client migration**
   - Desktop consumes cursor path
   - iOS consumes cursor path
   - Keep fallback to offset for emergency rollback

4. **Stability window**
   - Monitor duplicates/gaps reports
   - Validate deterministic cursor behavior

5. **Finalize**
   - Make cursor primary mode
   - Keep offset for compatibility window or deprecate with a planned timeline

---

## Acceptance Gates

- No duplicates/gaps in staged pagination tests
- `next_cursor` deterministic on repeated requests
- Desktop and iOS behavior matches under active conversation updates
- Rollback path documented and tested

---

## Testing Checklist

- [ ] Dual-mode backend works with both page and cursor params
- [ ] Desktop pagination works end-to-end using cursor
- [ ] iOS pagination works end-to-end using cursor
- [ ] Forced rollback to offset works cleanly
- [ ] Feature-flag/cutover controls documented

## Success Criteria

- [ ] Cursor migration completes without user-visible regressions
- [ ] Offset race-condition class is eliminated in production path
- [ ] Migration and rollback playbook exists and is tested

---

## Related Tickets

- `CONVERSATION-PAGINATION-001.md`
- `CONVERSATION-CURSOR-PAGINATION-001.md`
- `CONVERSATION-API-CONTRACT-001.md`
- `CONVERSATION-DATABASE-INDEXING-001.md`
