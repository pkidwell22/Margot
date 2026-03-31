# ARC-001 Canonical Runtime Boundaries

## Status: Complete (2026-03-28)

> Historical note: this ticket predates BAR-005. Any references below to
> `playwright_client.py` as an active transport are no longer current branch
> truth; see `documentation/architecture/canonical-runtime-matrix.md` for the
> updated runtime map.

## Goal

Define and enforce one active runtime boundary per major subsystem so engineers are not guessing between canonical, compatibility, and legacy paths.

## Why

The codebase had several places where current and older paths sit near each other. Even when the active path was documented, adjacency created implementation drift and review friction.

## Completed Work

### Canonical-path matrix (primary deliverable)

Produced as a durable architecture doc:

**`documentation/architecture/canonical-runtime-matrix.md`**

Covers: Google Workspace, Chat Coordinator, Research, MCP transports, Browser Control, Conversation Persistence, Memory, Devices/Notifications, Scheduled Tasks.

### Google Workspace boundaries (GCLR-001 through GCLR-005)

- Schemas extracted to `app/services/google_cloud/tool_schemas.py` (GCLR-001)
- Routing contract enforced with parity tests (GCLR-002)
- Cross-layer bypasses removed (GCLR-003)
- Compat runtime classes isolated in `compat_runtime.py` (GCLR-004)
- Tool implementations relocated to `app/services/google_cloud/tools/` (GCLR-005)
- Ownership headers and labels updated in all canonical and compat files

### Route retirement (ARC-002, Phase A + Phase 1)

- Deprecated conversation/memory shims removed from `chat.py`
- Deprecated `GET /api/cache-stats` removed from `admin.py`
- Deprecated `DELETE /devices/{token}` and `GET /devices/user/{user_id}` removed
- Deprecated `search.py` (410 stub) removed

### Non-Google MCP infrastructure assessed

At ticket completion time, `desktop_commander_client`, `github_client`, and
`playwright_client` in `app/mcp/` were treated as active subprocess MCP
transports. Current branch state differs: `desktop_commander_client` and
`github_client` remain active, while `playwright_client.py` was deleted in
BAR-005.

`app/mcp/tool_definitions.py` is a legitimate shared aggregator — it collects tool definitions from all subsystems for the coordinator and deep research subagents. Google-specific tool definitions were already separated to `app/services/google_cloud/tool_definitions.py`.

## Remaining Compatibility Code (intentionally kept)

- `chat.py` `__getattr__` re-export of `_TOOLS_CACHE` (backward-compat import)
- `ChatRequest.use_deep_research` field (maps to `light_research`)
- `specialized_research.py` (legacy research routes, still mounted)
- Google subprocess fallback infrastructure (`compat_runtime.py`, `google_cloud_client.py`, `google_cloud_mcp_server.py`)
- `default-user` config fallback in 4 locations (organizational debt, not a production bug)

These are labeled in the matrix and in code-adjacent comments. They remain because they either serve active consumers or act as safety-net fallback.

## Acceptance Criteria

- [x] each subsystem has a documented canonical entrypoint and ownership note
- [x] engineers can identify whether a nearby older path is still compatibility-only
- [x] root and subsystem docs align with actual code usage
- [x] at least three ambiguous runtime seams are turned into explicit follow-up cleanup tasks
