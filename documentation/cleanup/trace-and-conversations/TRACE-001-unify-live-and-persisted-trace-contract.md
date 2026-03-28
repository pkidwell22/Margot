# TRACE-001 Unify Live And Persisted Trace Contract

## Status: Complete (2026-03-27)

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
- `margot-ui/src/utils/legacyAdapter.ts`
- `margot-ui/src/hooks/useChat.ts`
- `IOS-APP/Margot/Models/TraceModels.swift` (still consumes `metadata.trace`)

## Final State

- completed persisted assistant turns on web render from `metadata.parts`
- live in-progress assistant turns on web render from live `activeParts`
- `metadata.trace` remains available for live trace/debug UI and for iOS compatibility
- iOS remains on the trace-based persisted path for now
- old web hydration/decomposition compatibility layers are no longer part of the completed-turn rendering flow

## Follow-Up

- optional future iOS adoption of `metadata.parts` for persisted-turn rendering
- broader conversation-contract cleanup still tracked in `CONV-001`
