# Parts-First Rendering: Compatibility Notes

## Status: Temporary Scaffolding (ICF-004)

This document describes the compatibility layer between the new parts-first
rendering model and the existing persistence format. This layer is
**intentionally temporary** — it exists to ship the interleaving fix without
requiring backend schema changes or data migration.

## What is temporary

### `legacyAdapter.ts`
- `buildTurnsFromLegacy(messages, traceEntries)` converts old `Message[]` +
  `ConversationTraceEntry[]` into `AssistantTurn[]` at render time.
- **Reloaded conversations lose true interleaving.** All trace parts are placed
  before the final text part. This matches pre-sprint rendering behavior — no
  regression — but does not preserve the interleaved order that was visible
  during live streaming.
- Remove this file when parts-based persistence ships.

### `hydrateConversationTraceEntries()` in `useChat.ts`
- Reconstructs `ConversationTraceEntry[]` from backend `message.metadata.trace`.
- Still uses `anchorMessageIndex` to link traces to messages.
- Remove or replace when parts-based persistence ships.

### `anchorMessageIndex` on `ConversationTraceEntry`
- Deprecated in the parts-first model (parts are ordered, not anchored by index).
- Still required by the persistence layer and the legacy adapter.
- Remove when parts-based persistence ships.

### Parallel `traceEntries` state in `useChat.ts`
- `traceEntries` state coexists with `activeParts` state.
- `traceEntries` feeds `buildTurnsFromLegacy()` for loaded conversations.
- `activeParts` feeds `buildStreamingTurn()` for live streaming.
- Once persistence stores parts directly, `traceEntries` can be removed.

## What is permanent (long-term model)

- `types/parts.ts` — `AssistantPart` union, `AssistantTurn` container
- `partsBuilder.ts` — streaming ingestion from SSE events
- `AssistantTurnView.tsx` — parts-based renderer
- `markdownConfig.tsx` — shared ReactMarkdown configuration

## Future work required

1. **Parts-based persistence:** Store `AssistantPart[]` in backend message
   metadata (alongside or replacing `ExecutionTrace`). This is the prerequisite
   for preserving interleaved order across reloads.

2. **Remove legacy adapter:** Once parts-based persistence ships,
   `buildTurnsFromLegacy`, `hydrateConversationTraceEntries`, and the parallel
   `traceEntries` state can all be removed.

3. **iOS adoption:** The `AssistantPart` union is framework-agnostic. iOS can
   adopt the same types when the backend stores parts natively.
