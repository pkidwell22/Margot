# TICKET-01: Bound In-Memory Registries

**Priority**: High  
**Effort**: 90 minutes  
**Risk**: Medium (lifecycle changes)  
**Status**: Ready for Implementation

---

## Overview

Add hard bounds (TTL and max entries) for process-global registries that currently grow without automatic eviction.

---

## Problem Evidence

- `margot-backend/app/routers/light_research.py` stores full run state in global `active_research`.
- `margot-backend/app/routers/specialized_research.py` stores full run state in global `active_research`.
- `margot-backend/app/routers/uploads.py` stores upload metadata in global `_file_storage`.

These maps are only pruned on explicit delete/manual cleanup paths.

---

## Required Changes

1. Introduce shared retention config values in `margot-backend/app/config.py`, for example:
   - `runtime_registry_max_entries`
   - `runtime_registry_ttl_hours`
   - `upload_registry_max_entries`
   - `upload_registry_ttl_hours`
2. In each affected router, add helper functions:
   - `prune_expired_entries()`
   - `enforce_max_entries()`
3. Call pruning in safe points:
   - before inserting a new registry entry,
   - in `status`/`history` endpoints,
   - and on completion/cancel paths.
4. For uploads, keep existing expiration semantics, but enforce max-entry cap even if files have not expired.
5. Log prune counts at `info` level with stable prefixes.

---

## Acceptance Criteria

- [ ] Registry sizes never exceed configured max entries.
- [ ] Completed old sessions are evicted automatically after TTL.
- [ ] Upload metadata map is automatically pruned without requiring `/api/files/cleanup`.
- [ ] Existing API responses remain backward compatible.
- [ ] Unit tests cover pruning behavior and cap behavior.

---

## Validation Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/pytest tests -q
```

---

## Claude Code Pitfalls / Clarifications

- Do not delete active in-progress sessions.
- Evict oldest completed/failed/cancelled first when enforcing max entries.
- Do not change existing endpoint URLs or response shapes.
