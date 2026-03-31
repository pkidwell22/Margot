# CONV-001 Conversation Persistence Contract Cleanup

## Status: Complete (2026-03-28)

## Goal

Clarify and simplify how conversations, messages, IDs, metadata, and exports persist across backend, web, and iOS.

## Completed Work

### Backend persistence (done)

- `metadata.parts` persisted on every new assistant message (`chat.py:846-851`, via `PartsAccumulator`)
- `PartsAccumulator` builds an ordered rendering timeline during streaming (text, reasoning, tool parts with true interleaving)
- Historical backfill tooling exists (`scripts/backfill_parts.py`, `scripts/lib/trace_to_parts.py`) — idempotent, resumable

### Web rendering (done)

- Completed-turn rendering uses `persistedParts` directly (from `metadata.parts`)
- Same-session streamed turns attach persisted parts on completion
- Old completed-turn trace reconstruction path removed (SHIM-003)
- `turnAdapter.ts` (renamed from `legacyAdapter.ts` 2026-03-28) converts `Message[]` → `AssistantTurn[]`
- `deserializePersistedParts.ts` maps backend JSON → typed `AssistantPart[]`
- Historical messages without `metadata.parts` now fall back to reconstructed parts from persisted `metadata.trace`, preserving desktop trace visibility during reload

### Web streaming (done)

- `partsBuilder.ts` ingests SSE trace events and builds parts in real-time
- Snapshots taken when re-render needed
- Parts available immediately to UI as streaming arrives

## Key Files

- `margot-backend/app/routers/chat.py`
- `margot-backend/app/services/parts_accumulator.py`
- `margot-backend/scripts/backfill_parts.py`
- `margot-backend/scripts/lib/trace_to_parts.py`
- `margot-ui/src/hooks/useChat.ts`
- `margot-ui/src/utils/deserializePersistedParts.ts`
- `margot-ui/src/utils/turnAdapter.ts`

## iOS `metadata.parts` Support (Phase 3, 2026-03-28)

- Created `IOS-APP/Margot/Models/AssistantPart.swift` — `AssistantPart` enum with text, reasoning, tool cases; `Codable` with type-discriminated decoding; forward-compatible (unknown types silently ignored)
- Added `parts: [AssistantPart]?` to `MessageMetadata` in `Message.swift`
- Added `hasTraceContent` and `traceDisplayItems` computed properties to `Message` — prefer `parts` when present, fall back to `trace` for historical messages
- Added `displayItemsFromParts()` converter in `AssistantPart.swift` — maps parts array to `[DisplayTraceItem]` for `ToolTraceSummary`
- Updated `ToolTraceSummary` in `ToolTraceFeed.swift` — added `init(items:)` that accepts pre-computed `[DisplayTraceItem]`; existing `init(trace:)` preserved
- Updated `ChatView.swift` — completed-turn trace summary now uses `message.hasTraceContent` + `message.traceDisplayItems` instead of directly checking `metadata.trace`

Historical messages without `parts` continue to render via `metadata.trace` fallback.

## Still Open (deferred)

### Database column cleanup

`tool_calls` and `tool_results` columns still exist in the `Message` model (`models/memory.py`). They are no longer used for rendering but remain as schema artifacts. Removing them requires a database migration. Harmless to leave.

### ID reconciliation documentation

Placeholder ID reconciliation across clients can still be tightened in documentation. Not blocking any implementation.
