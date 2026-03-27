# Trace Runbook

## Purpose

Operate and troubleshoot Margot's trace pipeline across live SSE traces, persisted per-message traces, and durable tool-execution telemetry.

## Canonical Files

- `margot-backend/app/services/trace.py`
- `margot-backend/app/routers/chat.py`
- `margot-backend/app/services/learning/trace_emitter.py`
- `margot-backend/app/models/task_trace.py`
- `margot-ui/src/hooks/useTrace.ts`
- `margot-ui/src/components/trace/`
- `IOS-APP/Margot/Models/TraceModels.swift`
- `IOS-APP/Margot/Views/ToolTraceFeed.swift`

## Trace Layers

### Live Interactive Trace

- emitted as SSE trace events during chat execution
- used by desktop/web and iOS live trace UIs

### Persisted Conversation Trace

- stored in assistant message metadata
- used when conversations reload later

### Durable Tool Telemetry

- buffered as `TaskTrace` rows via `trace_emitter.py`
- used for learning/diagnosis and execution telemetry

These are related layers, but they are not identical products.

## Key Endpoints

- `POST /api/chat/completions`
- `GET /api/conversations/{conversation_id}/messages`
- `GET /api/admin/launderer-stats`

There is no primary public "trace admin viewer" endpoint in the current architecture. The main operational validation path is chat execution plus conversation reload behavior.

## Basic Verification Flow

1. send a chat request that will trigger one or more tool calls
2. confirm live trace events appear during streaming
3. reload the conversation
4. confirm trace data rehydrates from message metadata
5. if laundering behavior matters, inspect launderer metrics separately

## Example Chat Verification

```bash
curl -X POST "http://127.0.0.1:8000/api/chat/completions" \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "Search for current oil prices and summarize"}],
    "stream": true,
    "user_id": "<USER_ID>",
    "conversation_id": "<CONVERSATION_ID>"
  }'
```

Then inspect the saved conversation messages for persisted assistant metadata.

## Launderer Observability

```bash
curl "http://127.0.0.1:8000/api/admin/launderer-stats"
```

Use this when you need to understand whether reinjected tool results were preserved, summarized, truncated, or already processed.

## Important Runtime Rules

- live traces are emitted from `margot-backend/app/routers/chat.py` through `margot-backend/app/services/trace.py`
- persisted conversation traces are saved into assistant message metadata
- durable `TaskTrace` rows are buffered in memory before flush
- flush/startup/shutdown lifecycle in backend app startup matters for durable telemetry reliability

## Cross-Client Reality

- desktop/web live rendering is further along on parts-first trace presentation
- desktop/web reload hydration still uses compatibility adaptation paths
- iOS builds live traces from SSE locally, then reloads persisted traces from message metadata
- small shape differences between live and reloaded traces can therefore be expected during debugging

## Common Confusions

### "I saw the trace live, but reload looks different"

This can be expected because live rendering and persisted hydration are not yet one perfectly unified path.

### "Launderer changed the reinjected content, so the trace is wrong"

Not necessarily. Trace, reinjection, and durable telemetry are related but separate concerns. Check launderer stats and persisted message metadata before concluding data was lost.

### "A tool ran but I cannot find a public trace endpoint for it"

Expected. Current operational debugging usually happens through:

- live SSE behavior
- reloaded conversation metadata
- DB-backed durable telemetry path

## Troubleshooting Checklist

1. verify the tool call actually occurred in chat runtime
2. verify live SSE trace rendering first
3. verify persisted conversation message metadata on reload
4. verify launderer metrics if payload shaping is in question
5. remember that durable `TaskTrace` rows are buffered before flush
6. restart backend cleanly if you suspect flush/startup issues during local development
