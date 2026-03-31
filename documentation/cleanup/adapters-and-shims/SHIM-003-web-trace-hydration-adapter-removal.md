# SHIM-003 Web Trace Hydration Adapter Removal

## Status: Complete

> Historical note: this ticket records the adapter-removal work as it happened.
> File names below may reflect implementation-time names; later cleanup renamed
> `legacyAdapter.ts` to `turnAdapter.ts`, and desktop reload now has a
> `metadata.trace` fallback only for historical messages that still lack
> `metadata.parts`.

## Goal

Remove web trace hydration adapters that existed because persisted conversation traces and live trace parts had different shapes. Completed assistant turns now render exclusively from `metadata.parts`.

## Why

The web stack previously used compatibility utilities (`hydrateTraceEntries.ts`, trace decomposition in `buildTurnsFromLegacy`, `traceEntries` state, `anchorMessageIndex` concept) to reconstruct rendering parts from `metadata.trace` for reloaded conversations. This added complexity and made trace bugs harder to reason about. With `metadata.parts` now persisted for all messages (including historical backfill), the fallback path is no longer needed.

## Completed Work

### Phase B (Final): Remove Trace Hydration Fallback Path

- Deleted `hydrateTraceEntries.ts` — no longer needed; all messages have `metadata.parts`
- Removed trace decomposition fallback from `legacyAdapter.ts` — `buildTurnsFromMessages()` now uses `persistedParts` only
- Removed `traceEntries` state, `activeTraceAnchorRef`, `reanchorActiveTraceToAssistant`, and the trace-to-traceEntries useEffect from `useChat.ts`
- Simplified `loadConversation()` — no longer calls `hydrateConversationTraceEntries()`
- Deleted `hydration.test.ts` — tested the old fallback pipeline
- Rewrote `legacyAdapter.test.ts` and `AssistantTurnView.test.ts` to validate the direct-path architecture
- Updated `deserializePersistedParts.ts` header to mark it as the canonical persisted-parts deserializer
- Updated `types.ts` `persistedParts` comment to remove SHIM-003 reference

### Phase A: Remove Dead Trace Persistence Scaffolding

- Removed localStorage trace persistence (`saveConversationTraces`, `loadConversationTraces`, `TRACE_STORAGE_KEY`)
- Removed the useEffect that persisted `traceEntries` to localStorage on every state change
- Simplified `loadConversation()` to use backend `metadata.trace` as the sole source for reloaded trace entries
- Deleted `COMPATIBILITY.md`

### Prerequisites (CONV-001 + TRACE-001 + Backfill)

- Backend writes `metadata.parts` for all new assistant messages (`parts_accumulator.py`)
- Historical messages backfilled with `metadata.parts` (`scripts/backfill_parts.py`)
- Same-session earlier turns gain `persistedParts` during streaming (attached in finally block)
- Web frontend deserializes `metadata.parts` via `deserializePersistedParts.ts`

## Final Rendering Architecture

```
Completed turns:  metadata.parts → deserializePersistedParts() → persistedParts → buildTurnsFromMessages()
Live streaming:   SSE events → partsBuilder → activeParts → buildStreamingTurn()
```

## What Remains (Live Trace/Debug State)

The following trace infrastructure is **not** part of SHIM-003 and remains for live streaming and debugging:

| Component | Why it stays |
|-----------|-------------|
| `useTrace` hook | Live trace display during active streaming |
| `trace`, `traceRef`, `handleTraceEvent` | SSE trace event processing |
| `partsBuilder` / `activeParts` | Live streaming parts timeline |
| `ExecutionTrace`, `TraceStep`, `ToolTrace` types | Used by live trace components |
| `buildStreamingTurn()` | Wraps live parts into AssistantTurn during streaming |
| `deserializePersistedParts.ts` | Canonical persisted-parts path (permanent) |
| `persistedParts` on `Message` | How persisted parts are attached to messages |

## Files Changed (Phase B)

| File | Change |
|------|--------|
| `margot-ui/src/utils/hydrateTraceEntries.ts` | **Deleted** |
| `margot-ui/src/utils/hydration.test.ts` | **Deleted** |
| `margot-ui/src/utils/legacyAdapter.ts` | Removed trace decomposition; added `buildTurnsFromMessages()` |
| `margot-ui/src/utils/legacyAdapter.test.ts` | Rewritten for direct-path architecture |
| `margot-ui/src/hooks/useChat.ts` | Removed `traceEntries` state, anchoring, hydration |
| `margot-ui/src/App.tsx` | Uses `buildTurnsFromMessages()`, no longer passes `traceEntries` |
| `margot-ui/src/components/AssistantTurnView.test.ts` | Rewritten using persistedParts |
| `margot-ui/src/utils/deserializePersistedParts.ts` | Updated header comment |
| `margot-ui/src/types.ts` | Updated `persistedParts` comment |
