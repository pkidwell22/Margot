# TICKET-05: Context Token Cache Bounds

**Priority**: Medium  
**Effort**: 60 minutes  
**Risk**: Low  
**Status**: Ready for Implementation

---

## Overview

Bound token-count caching in `ContextWindowManager` so long-lived processes do not accumulate unbounded message hash entries.

---

## Problem Evidence

- `margot-backend/app/services/context_manager.py` stores token counts in `_message_token_cache` without a size limit.

Even with bounded active messages per request, process lifetime can make this cache grow.

---

## Required Changes

1. Convert `_message_token_cache` to bounded policy:
   - LRU with max entries, or
   - periodic prune by size threshold.
2. Add configuration for cache max entries in `app/config.py`.
3. Add stats accessors on context manager:
   - current cache size,
   - cache hits/misses (optional but preferred).
4. Keep token-count behavior unchanged (accuracy + fallback logic).

---

## Acceptance Criteria

- [ ] Message token cache cannot grow beyond configured cap.
- [ ] Context pruning behavior remains identical functionally.
- [ ] Performance remains acceptable under repeated chat workloads.
- [ ] Tests cover cache cap and eviction behavior.

---

## Validation

- Run repeated synthetic calls to token counting and confirm stable cache size.
- Verify no regression in context pruning output.
