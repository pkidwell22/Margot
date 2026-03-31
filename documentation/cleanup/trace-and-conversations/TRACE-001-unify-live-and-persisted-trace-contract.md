# TRACE-001 Unify Live And Persisted Trace Contract

## Status: Complete (2026-03-28)

> Historical note: this ticket records the contract transition as it happened.
> Some file names and client details below reflect implementation-time state and
> were later cleaned up in follow-on work (for example `legacyAdapter.ts` was
> renamed to `turnAdapter.ts`, and iOS later adopted `metadata.parts` with
> `metadata.trace` fallback for historical messages).

## Goal

Define one canonical trace/rendering contract that narrows the gap between live streaming traces and reloaded persisted traces across backend, web, and iOS.

## Why

Right now the project has a stable live trace experience, but persistence and reload still rely on compatibility translation. That is one of the highest-value architecture cleanup targets because it affects debugging, UI consistency, and future feature work.

## Scope

- trace event shape emitted during live chat
- persisted assistant message trace metadata shape
- web hydration expectations
- iOS decode/render expectations
- documentation of intentional differences that must remain

## Completed Work

- Added `metadata.parts` as the canonical persisted rendering timeline for assistant turns
- Kept `metadata.trace` as the execution/debugging record
- Web now prefers `metadata.parts` for completed-turn rendering
- Same-session streamed turns now gain `persistedParts` after finalization
- Historical assistant messages can be backfilled to `metadata.parts`
- Legacy web trace-hydration rendering path has been removed

## Key Files

- `margot-backend/app/services/parts_accumulator.py`
- `margot-backend/app/routers/chat.py`
- `margot-backend/scripts/lib/trace_to_parts.py`
- `margot-ui/src/utils/deserializePersistedParts.ts`
- `margot-ui/src/utils/turnAdapter.ts` (named `legacyAdapter.ts` at implementation time)
- `margot-ui/src/hooks/useChat.ts`
- `IOS-APP/Margot/Models/TraceModels.swift` / `IOS-APP/Margot/Models/AssistantPart.swift`

## Final State

- completed persisted assistant turns on web render from `metadata.parts`
- live in-progress assistant turns on web render from live `activeParts`
- `metadata.trace` remains available for live trace/debug UI and historical fallback
- iOS now prefers `metadata.parts` for completed turns and falls back to `metadata.trace` for historical messages without parts
- old web hydration/decomposition compatibility layers are no longer part of the completed-turn rendering flow

## Follow-Up

- broader conversation-contract cleanup was completed in `CONV-001`
