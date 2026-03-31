# Trace And Reasoning

## Purpose

This document maps the trace/reasoning subsystem: how tool execution and reasoning events are emitted during streaming, persisted in message metadata, and rendered on reload across web and iOS surfaces.

The subsystem has two distinct concerns generated in parallel from the same event stream:

1. **Execution Trace** (`metadata.trace`) — hierarchical structure (steps → tools) used for debugging, learning workers, and diagnostics
2. **Rendering Parts** (`metadata.parts`) — flat ordered timeline preserving true interleaving of text, reasoning, and tool execution, used for UI display

Both are persisted in assistant message metadata. The system falls back from `metadata.parts` → `metadata.trace` for historical messages that predate the parts backfill.

## Canonical Backend Files

### Models

- `margot-backend/app/models/trace.py` — `TraceEvent`, `TraceEventType` enum, `ToolCategory` enum, `ToolStatus` enum, `OutputType` enum, event payload types, SSE formatting helpers
- `margot-backend/app/models/task_trace.py` — `TaskTrace` table for per-tool execution audit logging (LOBSTER3-001)

### Services

- `margot-backend/app/services/trace.py` — `record_trace_event()`, `emit_trace()`, `get_tool_category()`, `summarize_tool_input()`, `summarize_tool_output()`, error classification
- `margot-backend/app/services/parts_accumulator.py` — `PartsAccumulator`: builds ordered rendering-ready `AssistantPart[]` timeline during streaming
- `margot-backend/app/services/learning/trace_emitter.py` — `emit_trace()` for TaskTrace records: buffered writes, outcome classification, correlation tracking

### Router Integration

- `margot-backend/app/routers/chat.py` — ReAct loop: `emit_persisted_trace()` feeds both `record_trace_event()` and `parts_acc.ingest_trace_event()` in parallel, then `persist_assistant_response()` saves both to message metadata

### Backfill Tooling

- `margot-backend/scripts/lib/trace_to_parts.py` — `reconstruct_parts_from_trace()`: offline parts reconstruction from trace data
- `margot-backend/scripts/backfill_parts.py` — one-time migration script for historical messages (cursor-based, idempotent, dry-run capable)

## SSE Trace Event Types

All emitted as `type: "trace"` SSE events during streaming:

| Event | Payload | Purpose |
|-------|---------|---------|
| `step_start` | step | begin iteration |
| `reasoning` | step, text, is_partial | coordinator reasoning text |
| `provider_reasoning` | text, details[], has_opaque, is_partial | model reasoning tokens |
| `tool_start` | step, call_id, tool_name, display_name, category, input_summary, parallel_group | tool invocation begins |
| `tool_progress` | call_id, progress_text, progress_pct | mid-execution update |
| `tool_complete` | call_id, status, duration_ms, output_summary, output_type | tool success |
| `tool_error` | call_id, error, error_type, duration_ms, recoverable | tool failure |
| `step_complete` | step, has_more | iteration done |
| `subagent_start` | agent_name, task_summary | subagent begins |
| `subagent_step` | agent_name, step, tool_name | subagent progress |
| `subagent_complete` | agent_name, status, duration_ms | subagent done |
| `fallback` | original_model, fallback_model, reason | model switch during resilience |

## AssistantPart Types

The rendering timeline uses four part types:

| Type | Fields | Persisted |
|------|--------|-----------|
| `text` | content | yes |
| `reasoning` | text, source (coordinator/provider), step, hasOpaque | yes |
| `tool` | callId, toolName, displayName, category, status, inputSummary, outputSummary, outputType, durationMs, error | yes |
| `status` | status, detail | no (live only) |

## Active Flow: Live Streaming

1. ReAct loop in `chat.py` creates `trace_id`, empty `persisted_trace` dict, and `PartsAccumulator`
2. for each trace event, `emit_persisted_trace()` calls:
   - `record_trace_event(persisted_trace, event, data)` — mutates the hierarchical trace dict
   - `parts_acc.ingest_trace_event(event, data)` — builds the flat rendering timeline
   - `emit_trace(event, trace_id, data)` — formats and returns SSE line for the client
3. text chunks flow through `parts_acc.ingest_text()` (flushes pending reasoning, appends or creates TextPart)
4. at end of turn, `persist_assistant_response()` calls `parts_acc.finalize()` and saves both to message metadata:
   ```
   message.metadata = {
     trace: persisted_trace,   # hierarchical execution trace
     parts: finalized_parts,   # ordered rendering timeline
     model: ...,
   }
   ```

### PartsAccumulator Boundary Logic

- text arrival finalizes any pending reasoning (preserves text/reasoning interleaving)
- `step_start` flushes all pending content
- provider reasoning is emitted only if "meaningful" (>=5 words OR >=30 chars) or has opaque flag
- formatting repair: detects token-per-line output (70%+ single-word lines) and collapses to readable prose
- `finalize()` marks any still-running tools as error

## Active Flow: Reload / History Load

### Desktop / Web (parts-first)

1. `fetchConversationMessages()` returns messages with metadata
2. for each assistant message:
   - if `metadata.parts` exists: `deserializePersistedParts(metadata.parts, msgId)` → typed `AssistantPart[]`
   - else if `metadata.trace` exists: `deserializeTraceFallbackParts(metadata.trace, msgId, content)` → reconstructed parts
   - else: single `TextPart` from content
3. `buildTurnsFromMessages()` wraps messages into `AssistantTurn[]` for rendering

### iOS (parts-first with trace fallback)

1. assistant messages decoded from API response
2. if `metadata.parts` present: decoded via `AssistantPart` Codable enum (text/reasoning/tool discriminator)
3. if `metadata.parts` absent: falls back to `metadata.trace` for historical messages
4. both paths normalize to `DisplayToolCall` for unified rendering in `ToolTraceFeed`

## Trace Fallback Behavior

`deserializeTraceFallbackParts()` reconstructs parts from `metadata.trace` when `metadata.parts` is absent (pre-backfill messages):

- per-step ordering: coordinator reasoning → provider reasoning → tool calls
- all trace parts precede the final text part
- **no true interleaving** — this is the key fidelity difference from live parts
- provider reasoning filtering applies (meaningfulness threshold, formatting repair)
- the backfill script (`backfill_parts.py`) applies the same reconstruction offline

## Learning Trace (TaskTrace)

Separate from the SSE/rendering trace, `trace_emitter.py` records every tool execution for procedural learning:

- `TaskTrace` table: tool_name, tool_arguments, outcome (success/error/empty/partial), result_summary, duration_ms
- buffered in memory, auto-flushed at >=50 traces or 60-second timer
- linked to user_message_id for per-turn attribution
- indexed for diagnosis worker queries
- `update_trace_summarizer_fields()` marks traces as summarized post-hoc

This is a diagnostic/learning concern, not a rendering concern.

## Client Surfaces

### Desktop / Web

**Hooks:**
- `margot-ui/src/hooks/useTrace.ts` — `handleTraceEvent()`: receives SSE events, maintains `ExecutionTrace` state; `finalizeTrace()`: marks running tools as error/success; provider reasoning enrichment with detail extraction and normalization
- `margot-ui/src/hooks/useChat.ts` — integrates `useTrace` + `partsBuilder`; routes SSE events to both systems

**Utils:**
- `margot-ui/src/utils/partsBuilder.ts` — `createPartsBuilder()`, `ingestTextChunk()`, `ingestTraceEvent()`, `finalizeParts()`, `snapshotParts()`: pure-function parts construction matching backend `PartsAccumulator` logic
- `margot-ui/src/utils/deserializePersistedParts.ts` — load completed turn parts from metadata
- `margot-ui/src/utils/deserializeTraceFallbackParts.ts` — legacy fallback reconstruction
- `margot-ui/src/utils/turnAdapter.ts` — `buildTurnsFromMessages()`: Message[] → AssistantTurn[]

**UI components:**
- `margot-ui/src/components/trace/TraceView.tsx` — main trace container (live execution view, compact summary after completion)
- `margot-ui/src/components/trace/TraceStep.tsx` — per-step with reasoning + tool calls
- `margot-ui/src/components/trace/ToolCallCard.tsx` — single tool execution (status, input, type-aware output, duration)
- `margot-ui/src/components/trace/ReasoningBlock.tsx` — coordinator and provider reasoning display

### iOS

- `IOS-APP/Margot/Models/AssistantPart.swift` — Codable enum (text/reasoning/tool); `displayItemsFromParts()` converts to grouped display items
- `IOS-APP/Margot/Models/TraceModels.swift` — `TraceEventPayload` enum for live SSE events; `DisplayToolCall` unified display model
- `IOS-APP/Margot/Views/ToolTraceFeed.swift` — trace rendering in conversation view
- `IOS-APP/Margot/Views/ChatView.swift` — integrates trace feed with message rendering

## Live / Reload Parity

### Where Parity Holds

- reasoning normalization: backend and frontend implement identical text repair (token-per-line detection, unicode normalization)
- meaningfulness filtering: same threshold (>=5 words OR >=30 chars) on both sides
- provider reasoning detail extraction: both walk `details[]` array extracting `reasoning.text` and `reasoning.summary`
- tool categorization: mapped by backend, persisted, deserialized on frontend

### Where Parity Diverges

- **text/reasoning interleaving**: live streaming preserves true interleaving; trace-fallback deserialization places all trace parts before text (no interleaving)
- **StatusPart**: live-only, never persisted, transient animated status messages
- **enrichment depth**: live parts can optionally enrich from full trace ref (outputFull, tokenUsage); persisted parts contain only what was saved
- the backfill script restores interleaving for historical messages, closing this gap over time

## Important Invariants

- `metadata.parts` is the canonical rendering contract; `metadata.trace` is the diagnostic/debugging contract
- both are written in parallel during streaming from the same event source
- trace persistence is conversation-message-centered, not a separate first-class timeline system
- backend ensures causal event ordering: `step_start` → events → `step_complete`
- if a tool is still "running" when the stream ends, both backend and frontend mark it as error
- `StatusPart` is transient (live-only) and never survives persistence
- provider reasoning with `hasOpaque=true` is always emitted even if text is empty (signals encrypted/locked reasoning)

## Gotchas

- true live/reload trace interleaving is not fully preserved for messages that lack `metadata.parts` — reloaded conversations are adapted into a compatible representation rather than replaying the exact live parts stream
- the backfill script is idempotent and cursor-based but is a one-time migration tool, not an ongoing process
- `TaskTrace` (learning) and SSE trace (rendering) are related but distinct pipelines — changes to one do not automatically affect the other
- tool category mapping covers 100+ tools in a hardcoded dict; new tools default to "tool" (wrench icon) until added
- provider reasoning formatting repair must stay in sync across backend (`trace.py`), frontend (`useTrace.ts`, `partsBuilder.ts`), and fallback deserialization (`deserializeTraceFallbackParts.ts`)

## Active vs Compatibility

### Active

- `margot-backend/app/services/trace.py`
- `margot-backend/app/services/parts_accumulator.py`
- `margot-backend/app/models/trace.py`
- `metadata.parts` persistence path
- `margot-ui/src/utils/partsBuilder.ts`
- `margot-ui/src/utils/deserializePersistedParts.ts`
- `margot-ui/src/utils/turnAdapter.ts`
- `IOS-APP/Margot/Models/AssistantPart.swift`

### Compatibility / Transitional

- `metadata.trace` fallback rendering via `deserializeTraceFallbackParts.ts` — used for historical messages without `metadata.parts`
- `margot-backend/scripts/backfill_parts.py` — migration tooling for closing the trace-fallback gap
- database `tool_calls`/`tool_results` columns — still exist but unused for rendering
