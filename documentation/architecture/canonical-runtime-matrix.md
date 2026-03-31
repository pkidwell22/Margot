# Canonical Runtime Matrix

System-of-record table mapping each backend subsystem to its canonical, compatibility, and legacy paths. Produced as the primary deliverable of ARC-001.

Last verified: 2026-03-31

## How to read this table

- **Canonical** — the active, preferred code path. New work should build here.
- **Compatibility** — still wired and may handle fallback traffic, but not the preferred direction. Labeled in code.
- **Legacy** — deprecated or removed. Listed only if traces remain in docs or config.

---

## Google Workspace

| Role | Path | Notes |
|------|------|-------|
| **Canonical** runtime | `app/services/google_cloud/runtime.py` → `DirectGoogleRuntime` | Protocol, enum, MUTATING_TOOLS, canonical class |
| **Canonical** runtime selector | `app/services/google_cloud/runtime_selector.py` → `execute_with_fallback()` | Routes every Google tool call; lazy subprocess fallback |
| **Canonical** credential provider | `app/services/google_cloud/credential_provider.py` | Per-tool routing via `TOOL_CONNECTION_TYPE` |
| **Canonical** tool schemas | `app/services/google_cloud/tool_schemas.py` | Single source of truth for 108 tool definitions |
| **Canonical** tool implementations | `app/services/google_cloud/tools/*.py` | Gmail, Drive, Sheets, Calendar, Docs, Slides, PageSpeed, helpers (GCLR-005) |
| **Canonical** tool handlers | `app/services/google_cloud/productivity_tools.py`, `marketing_tools.py` | Direct-mode dispatch |
| Compatibility runtime | `app/services/google_cloud/compat_runtime.py` | SubprocessGoogleRuntime, ShadowGoogleRuntime (GCLR-004) |
| Compatibility transport | `app/mcp/google_cloud_client.py` | Subprocess MCP client (used by SubprocessGoogleRuntime) |
| Compatibility server | `app/mcp/google_cloud_mcp_server.py` | Subprocess MCP server target |
| Compatibility comparator | `app/services/google_cloud/shadow_comparator.py` | Shadow-mode telemetry (dormant) |

GCLR-001 through GCLR-005 completed this separation. Subprocess infrastructure remains as safety-net fallback.

## Chat Coordinator

| Role | Path | Notes |
|------|------|-------|
| **Canonical** entry | `app/routers/chat.py` → `POST /api/chat/completions` | Chat completion endpoint (returns SSE stream) |
| **Canonical** tool execution | `app/routers/chat_tools.py` | Tool dispatch, parallel execution |
| **Canonical** LLM service | `app/services/llm_service.py` | ReAct loop, model selection |
| **Canonical** tool routing | `app/services/meta_router.py` | Routes tool names to MCP servers/services |
| **Canonical** tool definitions (aggregator) | `app/mcp/tool_definitions.py` | Aggregates all tool defs for coordinator/subagents |
| **Canonical** Google tool definitions | `app/services/google_cloud/tool_definitions.py` | Google-specific tool defs for LLM consumption |
| Compatibility | `chat.py` `__getattr__` re-export of `_TOOLS_CACHE` | Backward-compat import path (lines 104-114) |
| Compatibility | `ChatRequest.use_deep_research` field | Maps to `light_research` (line 565, 2785) |

## Research

| Role | Path | Notes |
|------|------|-------|
| **Canonical** light research | `app/routers/light_research.py` | 4-perspective parallel research |
| **Canonical** deep research v2 | `app/routers/deep_research_v2.py` | Multi-agent premium research |
| **Canonical** subagent base | `app/services/deep_research/base_subagent.py` | Shared subagent infrastructure |
| Compatibility | `app/routers/specialized_research.py` | Legacy research routes (backward compat, still mounted) |

## MCP Subprocess Transports (non-Google)

| Role | Path | Notes |
|------|------|-------|
| **Active** Desktop Commander | `app/mcp/desktop_commander_client.py` | File/terminal operations via subprocess |
| **Active** GitHub | `app/mcp/github_client.py` | GitHub operations via subprocess (sequential due to stdio) |
| Removed | `app/mcp/playwright_client.py` | Deleted in BAR-005; browser automation no longer uses subprocess Playwright |

Desktop Commander and GitHub remain active subprocess transports. Playwright was removed in BAR-005 and should not be treated as an active MCP transport.

## Browser Control

| Role | Path | Notes |
|------|------|-------|
| **Canonical** browser tool entry | `app/mcp/tools/browser_control.py` | Coordinator-facing browser tool |
| **Canonical** browser agent | `app/services/browser/agent.py` | Browser Use wrapper for browser tasks |
| **Canonical** browser config | `app/services/browser/config.py` | Builds Browser Use browser + LLM objects |
| **Canonical** CDP readiness helper | `app/services/browser_control/connection.py` | Chrome status/tab inspection and CDP checks |
| Compatibility / transitional | `app/routers/browser.py` | Readiness/status endpoints, not the main automation path |
| Compatibility / transitional | `app/routers/recording.py`, `app/services/browser_control/recording_service.py` | Present but intentionally non-functional after BAR-005 |
| Removed | `app/services/browser_control/agent.py`, `orchestrator.py`, `ralph_loop.py` | Deleted in BAR-005 |
| Removed | `app/mcp/tools/browser_lite.py` | Deleted in BAR-005 |

## Conversation Persistence

| Role | Path | Notes |
|------|------|-------|
| **Canonical** message persistence | `app/routers/chat.py` (lines 846-851) | Persists `metadata.parts` via PartsAccumulator |
| **Canonical** parts builder | `app/services/parts_accumulator.py` | Builds rendering timeline during streaming |
| **Canonical** conversation CRUD | `app/routers/conversations.py` | `/api/conversations/*` |
| **Canonical** web turn adapter | `margot-ui/src/utils/turnAdapter.ts` | Message[] → AssistantTurn[] |
| **Canonical** parts deserializer | `margot-ui/src/utils/deserializePersistedParts.ts` | JSON → typed AssistantPart[] |
| Backfill tooling | `scripts/backfill_parts.py`, `scripts/lib/trace_to_parts.py` | Historical migration |
| Gap | iOS `Message.swift` | Missing `parts` field; still uses `metadata.trace` |

## Memory

| Role | Path | Notes |
|------|------|-------|
| **Canonical** memory routes | `app/routers/memory.py` | `/api/memory/*` |
| **Canonical** memory manager | `app/memory/memory_manager.py` | Orchestrates 4 layers |
| **Canonical** memory extractor | `app/memory/memory_extractor.py` | LLM-based extraction |

## Device / Notifications

| Role | Path | Notes |
|------|------|-------|
| **Active** WS connection tracking | `app/routers/devices.py` → `POST /devices/register` | Called by iOS on reconnect; writes to `device_registrations` |
| **Canonical** APNs token management | `app/routers/devices.py` → `POST /devices/apns-token` | Real push token storage |
| **Canonical** notification stats | `app/routers/devices.py` → `GET /notifications/stats` | Dispatch counters |
| Removed | `DELETE /devices/{token}`, `GET /devices/user/{user_id}` | Removed in ARC-002 Phase 1 (2026-03-28) |
| Removed | `app/routers/search.py` | 410 stub removed in ARC-002 Phase 1 (2026-03-28) |

## Scheduled Tasks

| Role | Path | Notes |
|------|------|-------|
| **Canonical** routes | `app/routers/scheduled_tasks.py` | Full CRUD + run/stop/pause/resume |
| **Canonical** executor | `app/workers/task_executor.py` | Background task execution |
