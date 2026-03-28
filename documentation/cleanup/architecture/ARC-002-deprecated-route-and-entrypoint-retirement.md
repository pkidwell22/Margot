# ARC-002 Deprecated Route And Entrypoint Retirement

## Status: Complete (2026-03-28)

## Goal

Identify and retire deprecated route shims and misleading entrypoints that continue to shape implementation behavior or engineer assumptions.

## Completed Work

### Phase A (2026-03-27)

- removed deprecated conversation route shims from `margot-backend/app/routers/chat.py`
- removed deprecated memory route shims from `margot-backend/app/routers/chat.py`
- removed deprecated `GET /api/cache-stats` from `margot-backend/app/routers/admin.py`
- updated tests and docs to use canonical `/api/conversations/*` and `/api/memory/*` routes

### Phase 1 (2026-03-28)

- removed deprecated `DELETE /devices/{device_token}` from `margot-backend/app/routers/devices.py` — zero active code or test consumers (verified via grep across iOS, web, and backend)
- removed deprecated `GET /devices/user/{user_id}` from `margot-backend/app/routers/devices.py` — zero active code or test consumers
- removed `margot-backend/app/routers/search.py` (34-line 410 Gone stub) and deregistered from `main.py` — zero active code or test consumers; only self-referenced its own deprecation message

## Remaining Work

### `POST /devices/register` — relabeled as active (Phase 3, 2026-03-28)

Investigation confirmed `device_registrations` is **written but never read** in production: `unregister_device()` and `get_user_devices()` had zero remaining callers after Phase 1 route removal. The orphaned service methods were removed from `notification_service.py`.

Despite the table being write-only, iOS `WebSocketManager.swift:231` actively calls the endpoint on every WS reconnect. The endpoint was relabeled:
- removed `deprecated=True` marker from route decorator
- updated docstring to document its purpose (WS connection tracking) vs APNs registration
- updated module docstring to note write-only status and cleanup path

Future cleanup: either start reading `device_registrations` for presence/targeting, or update iOS to stop calling the endpoint and remove both the endpoint and the table.

### Low-priority backward compat in `chat.py` (deferred)

- `ChatRequest.use_deep_research` field (line 565) — mapped to `light_research` at line 2785. Removal requires verifying zero client consumers.
- `__getattr__` re-export of `_TOOLS_CACHE` (lines 104-114) — backward-compat import path. Removal requires verifying zero external consumers.

These are optional tail cleanup, not blocking any higher-priority work.

### `specialized_research.py` (deferred)

Still mounted as a legacy research router. Low priority; does not cause confusion given the canonical-path matrix now documents it.

## Acceptance Criteria

- [x] new engineers can discover the right route without relying on old shims
- [x] at least one deprecated route cluster is either removed or clearly quarantined
- [x] compatibility routes that remain are labeled with explicit exit criteria

## Guardrail

Do not break existing clients without first confirming whether the route is still actively consumed.
