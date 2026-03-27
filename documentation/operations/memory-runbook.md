# Memory Runbook

## Purpose

Operate, verify, and troubleshoot Margot's memory subsystem without confusing runtime memory observability, user memory APIs, and conversation persistence.

## Canonical Files

- `margot-backend/app/routers/memory.py`
- `margot-backend/app/services/memory/memory_manager.py`
- `margot-backend/app/services/memory/short_term.py`
- `margot-backend/app/services/memory/semantic.py`
- `margot-backend/app/services/memory/episodic.py`
- `margot-backend/app/services/memory/procedural.py`
- `margot-backend/app/models/memory.py`

## What Is Active

- short-term persistence through conversations/messages
- semantic extraction and retrieval
- episodic summary extraction and retrieval
- procedural retrieval
- learning-pipeline procedural writeback

## What To Remember

- persistence and memory injection are not the same thing
- `user_id` controls identity/persistence scope
- `enable_memory` controls memory retrieval/extraction behavior in chat
- old `default-user` examples are legacy and should not guide current usage

## Primary Endpoints

### User Memory APIs

- `GET /api/memory/stats`
- `GET /api/memory/semantic`
- `DELETE /api/memory/semantic/{memory_id}`

### Runtime Observability

- `GET /api/admin/memory-stats`

This admin endpoint is process/runtime observability, not the same as user memory stats.

## Basic Verification

### Get user memory stats

```bash
curl "http://127.0.0.1:8000/api/memory/stats?user_id=<USER_ID>"
```

### List semantic memories

```bash
curl "http://127.0.0.1:8000/api/memory/semantic?user_id=<USER_ID>&limit=20"
```

### Filter semantic memories by category

```bash
curl "http://127.0.0.1:8000/api/memory/semantic?user_id=<USER_ID>&category=preference&limit=20"
```

### Delete a semantic memory

```bash
curl -X DELETE "http://127.0.0.1:8000/api/memory/semantic/<MEMORY_ID>?user_id=<USER_ID>"
```

### Inspect runtime/process memory pressure

```bash
curl "http://127.0.0.1:8000/api/admin/memory-stats"
```

## Chat-Side Verification

Use a normal chat request with memory enabled and then inspect conversation/message persistence.

Example checks:

- confirm the conversation persists
- confirm assistant response is saved
- confirm semantic/episodic extraction appears after background processing delay

Important: extraction is eventual/background, not guaranteed to appear immediately with the first response payload.

## Common Confusions

### "Memory is off but the conversation still saved"

That can be expected. Persistence can still occur when `user_id` is present even if broader memory injection is not the focus.

### "Admin memory-stats does not show my memories"

Expected. `GET /api/admin/memory-stats` is runtime/process observability.

### "Procedural memory is not being created from chat text"

Current architecture emphasizes procedural retrieval plus learning-pipeline writeback rather than relying on the older chat-text extraction path.

## Troubleshooting Checklist

1. verify backend is running and DB is reachable
2. verify you are using the correct `user_id`
3. verify chat requests actually send `enable_memory` when testing retrieval
4. wait for background extraction before concluding semantic/episodic creation failed
5. check canonical routes in `margot-backend/app/routers/memory.py`, not deprecated chat-prefixed shims

## Legacy Warnings

- deprecated `/api/chat/memory/*` routes still exist for compatibility
- do not build new tooling or debugging flow on those deprecated routes
- do not use stale docs that reference `default-user` as the active identity pattern
