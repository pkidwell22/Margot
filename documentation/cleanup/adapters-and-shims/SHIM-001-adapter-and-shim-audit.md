# SHIM-001 Adapter And Shim Audit

## Status: Audit Complete (2026-03-27)

> Historical note: this audit predates BAR-005. Browser-related KEEP decisions
> below were accurate at audit time but not all remain current branch truth.

This document is the authoritative decision record for all adapter/shim cleanup in the Margot codebase. Future cleanup tickets (SHIM-003, ARC-002, TRACE-001, CONV-001) should reference this audit rather than duplicate discovery.

## Classification Rules

### Keep

- external provider adapters (LLM, MCP, browser automation)
- platform boundary bridges
- permanent streaming/rendering infrastructure
- display adapters that normalize data models for rendering

### Keep For Now

- migration-era constructs that should be revisited when their parent cleanup completes

### Replace

- internal translators masking contract drift between active subsystems
- hydration layers that exist because persisted and live shapes disagree

### Delete

- pure compatibility wrappers whose canonical replacement already exists
- dead alias paths that only preserve obsolete usage
- deprecated route shims with confirmed zero active clients

---

## Audit Table

### Backend: External Boundary Adapters (KEEP)

| # | File | Category | Decision |
|---|------|----------|----------|
| 1 | `app/services/models/adapters/base.py` | LLM provider ABC | KEEP |
| 2 | `app/services/models/adapters/openrouter_chat.py` | LLM provider adapter | KEEP |
| 3 | `app/services/models/adapters/__init__.py` | LLM singleton factory | KEEP |
| 4 | `app/services/browser_v2/tools/adapter.py` | MCP boundary adapter | KEEP at audit time; removed in BAR-005 |
| 5 | `app/services/browser_control/upwork_adapter.py` | Domain workflow adapter | KEEP at audit time; removed in BAR-005 |
| 6 | `app/mcp/desktop_commander_client.py` | MCP transport client | KEEP |
| 7 | `app/mcp/github_client.py` | MCP client | KEEP |
| 8 | `app/mcp/playwright_client.py` | MCP client | KEEP at audit time; removed in BAR-005 |

### Backend: Canonical Services (KEEP)

| # | File | Category | Decision |
|---|------|----------|----------|
| 9 | `app/services/context_launderer.py` | Canonical tool-result processing | KEEP |
| 10 | `app/services/trace.py` | Canonical trace infrastructure | KEEP (evolves per TRACE-001) |
| 11 | `app/mcp/tool_router.py` | Tool dispatcher | KEEP |

### Backend: Google Cloud Runtime (KEEP FOR NOW)

Default mode is `"direct"` (`app/config.py:216`). `DirectGoogleRuntime` is the active canonical runtime.

| # | File | Category | Decision | Revisit When |
|---|------|----------|----------|--------------|
| 12 | `app/services/google_cloud/runtime.py` | Migration facade (protocol + 3 impls) | KEEP FOR NOW | After DCR-003/006 confirms all tools work in direct mode, remove SubprocessGoogleRuntime + ShadowGoogleRuntime |
| 13 | `app/services/google_cloud/runtime_selector.py` | Runtime selector + fallback logic | KEEP FOR NOW | Simplify after SubprocessGoogleRuntime removed |
| 14 | `app/mcp/google_cloud_client.py` | Subprocess MCP wrapper (legacy path) | KEEP FOR NOW | Remove when subprocess path retired |

### Backend: Deprecated Routes (DELETE)

#### Completed (ARC-002a, 2026-03-27)

| # | Former Location | What Was Removed |
|---|-----------------|------------------|
| 15 | `chat.py:3555` | `GET /api/chat/conversations` shim (forwarded to conversations router + added metadata enrichment) |
| 16 | `chat.py:3626` | `GET /api/chat/conversations/{id}` shim |
| 17 | `chat.py:3640` | `DELETE /api/chat/conversations/{id}` shim |
| 18 | `chat.py:3658` | `GET /api/chat/memory/stats` shim |
| 19 | `chat.py:3666` | `GET /api/chat/memory/semantic` shim |
| 20 | `chat.py:3676` | `DELETE /api/chat/memory/semantic/{id}` shim |
| 21 | `admin.py:163` | `GET /api/cache-stats` (deprecated notice endpoint) |

Evidence: grep confirmed zero clients in margot-ui and IOS-APP for all removed routes. Canonical `/api/conversations` endpoint already includes `Conversation.meta` in list responses (`conversation_service.py:571`).

#### Still Present -- Blocked on iOS Release

| # | File:Line | Route | Decision | Blocker |
|---|-----------|-------|----------|---------|
| 22 | `devices.py:71` | `POST /api/devices/register` | DELETE after iOS update | iOS calls this via `WebSocketManager.swift:231` |
| 23 | `devices.py:108` | `DELETE /api/devices/{token}` | DELETE after iOS update | Same blocker |
| 24 | `devices.py:127` | `GET /api/devices/user/{user_id}` | DELETE after iOS update | Same blocker |

#### Still Present -- Not Urgent

| # | File:Line | Route | Decision | Notes |
|---|-----------|-------|----------|-------|
| 25 | `search.py` (entire file) | `POST /api/search/web` → HTTP 410 | KEEP or DELETE (explicit decision needed) | Deleting changes 410 Gone (with migration message) to 404. Not urgent. |

### Backend: Minor Compat Constructs (KEEP)

| # | File:Line | Category | Decision | Notes |
|---|-----------|----------|----------|-------|
| 26 | `chat.py:103-113` | `__getattr__` re-export of `_TOOLS_CACHE` | KEEP | 10 lines, zero actual consumers, harmless |
| 27 | `chat.py:564` | `use_deep_research` param alias | KEEP | One-line alias, prevents client breakage |
| 28 | `light_research.py:455-488` | Knowledge graph 501 stubs | KEEP | 34 lines, clear 501 response |
| 29 | `light_research.py:148,210` | `entities_found` field compat | KEEP | Single field, zero maintenance cost |

### Web Frontend: Temporary Adapters (REPLACE)

| # | File | Category | Decision | Blocked By |
|---|------|----------|----------|------------|
| 30 | `legacyAdapter.ts` `buildTurnsFromLegacy()` | Temporary compat adapter | REPLACE | CONV-001 → SHIM-003 |
| 31 | `legacyAdapter.ts` `buildStreamingTurn()` | Streaming helper | KEEP | N/A (not an adapter) |
| 32 | `hydrateTraceEntries.ts` `hydrateConversationTraceEntries()` | Temporary hydration adapter | REPLACE | CONV-001 → SHIM-003 |
| 33 | `hydrateTraceEntries.ts` `repairLegacyReasoningFormatting()` | Temporary data repair | REPLACE (via backfill) | CONV-001 backfill |
| 34 | `hydrateTraceEntries.ts` `getMeaningfulProviderReasoning()` | Quality filter | REPLACE (move to backend) | CONV-001 |

### Web Frontend: Permanent Infrastructure (KEEP)

| # | File | Category | Decision |
|---|------|----------|----------|
| 35 | `partsBuilder.ts` | Streaming ingestion engine | KEEP |
| 36 | `types/parts.ts` | Parts data model | KEEP |
| 37 | `hooks/useTrace.ts` | Live trace state | KEEP |
| 38 | `utils/COMPATIBILITY.md` | Compatibility doc | DELETE when SHIM-003 completes |

### iOS: Display Adapters (KEEP)

| # | File | Category | Decision |
|---|------|----------|----------|
| 39 | `TraceModels.swift` `LiveToolCall.asDisplay` | Display adapter | KEEP |
| 40 | `TraceModels.swift` `PersistedToolCall.asDisplay` | Display adapter | KEEP |
| 41 | `TraceModels.swift` `MessageTrace.displayItems` | Display adapter | KEEP |
| 42 | `StreamingState.swift` | Streaming accumulator | KEEP |
| 43 | `ReasoningHelpers.swift` `normalizeText()` | Temporary data repair | KEEP (annotate as temporary). Remove after CONV-001 backfill. |
| 44 | `ReasoningHelpers.swift` `extractQuestion()`, `isMeaningfulProviderReasoning()` | Permanent utility | KEEP |
| 45 | `APIClient.swift:53-86` | Date format compat | KEEP (required due to backend date precision variance) |

### Previously Completed

| # | File | Ticket | Date |
|---|------|--------|------|
| 46 | `tool_summarizer.py` | SHIM-002 | 2026-03-27 |

---

## Execution Order

```
Phase 1 (DONE): SHIM-002 + ARC-002a
  ✓ Deleted tool_summarizer.py
  ✓ Deleted 6 chat.py route shims + cache-stats endpoint

Phase 2 (After iOS release):
  ARC-002b: Delete 3 device registration shims from devices.py

Phase 3 (Design pass):
  TRACE-001 + CONV-001: Define canonical persisted parts contract

Phase 4 (After CONV-001 implementation):
  SHIM-003: Remove web trace adapters (phased)

Phase 5 (After SHIM-003 validated):
  iOS adoption of metadata.parts (optional)

Phase 6 (After DCR-003/006):
  DCR-007: Retire SubprocessGoogleRuntime + google_cloud_client.py
```

## Guardrails

- Do NOT remove exact Workspace payload preservation
- Do NOT delete external provider adapters (#1-8)
- Do NOT collapse iOS/web differences unless the contract truly unifies
- Do NOT degrade live trace UX to simplify persistence
- Do NOT delete deprecated routes without grep evidence of zero active consumers
- Do NOT introduce new compatibility adapters -- fix root causes
