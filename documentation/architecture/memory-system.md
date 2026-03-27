# Memory System

## Purpose

This document maps Margot's active memory architecture, how it integrates with chat persistence, and what is currently active versus partial or compatibility-only.

## Canonical Backend Files

### Orchestration

- `margot-backend/app/services/memory/memory_manager.py`

### Memory Layers

- `margot-backend/app/services/memory/short_term.py`
- `margot-backend/app/services/memory/semantic.py`
- `margot-backend/app/services/memory/episodic.py`
- `margot-backend/app/services/memory/procedural.py`

### Extraction And Embeddings

- `margot-backend/app/services/memory/extractor.py`
- `margot-backend/app/services/memory/embeddings.py`

### Models And API

- `margot-backend/app/models/memory.py`
- `margot-backend/app/routers/memory.py`

### Main Runtime Integration

- `margot-backend/app/routers/chat.py`

## Layer Model

### Short-Term Memory

- backed by conversations and messages
- role: persistence and recent context for the current thread
- active and foundational

### Semantic Memory

- backed by `semantic_memories`
- role: durable facts, preferences, entities, and reusable context
- active for extraction and retrieval

### Episodic Memory

- backed by `episodic_memories`
- role: conversation summaries with importance/topic structure
- active for summarization and retrieval

### Procedural Memory

- backed by `procedural_memories`
- role: reusable workflows and playbooks
- retrieval is active
- conversation-text-based writeback is not the main path right now

## Active Flow

1. chat request enters `margot-backend/app/routers/chat.py`
2. if `user_id` exists, conversation/message persistence still happens
3. if `enable_memory` is true, the runtime asks `MemoryManager` for retrieved context
4. retrieved context is injected as a separate system-style memory block
5. assistant output is persisted back into short-term memory
6. background extraction runs after response completion

## Important Invariants

- persistence and memory injection are related but not identical
- `user_id` enables persistence identity
- `enable_memory` controls memory retrieval/extraction behavior
- Docs/trace work can be persisted even when broader memory injection is not the focus
- retrieval thresholds live at the manager/service layer and shape what context is surfaced

## Procedural Memory Reality

- procedural retrieval is active
- procedural creation now leans on the learning pipeline rather than simple chat-text extraction
- relevant files:
  - `margot-backend/app/services/learning/worker.py`
  - `margot-backend/app/services/learning/feedback.py`

## API Surface

### Canonical

- `GET /api/memory/stats`
- `GET /api/memory/semantic`
- `DELETE /api/memory/semantic/{memory_id}`

from `margot-backend/app/routers/memory.py`

### Compatibility

- deprecated `/api/chat/memory/*` shims still exist in `margot-backend/app/routers/chat.py`

Do not build new memory features on those deprecated chat-prefixed shims.

## Client Reality

### Desktop / Web

- `margot-ui/src/utils/chatStreamTransport.ts` sends `enable_memory`
- `margot-ui/src/utils/userManager.ts` locks to the canonical user identity
- no dedicated full memory-management UI exists yet

### iOS

- `IOS-APP/Margot/Models/ChatRequest.swift`
- `IOS-APP/Margot/ViewModels/ChatViewModel.swift`
- `IOS-APP/Margot/ViewModels/AppSettings.swift`
- iOS also sends memory-related request settings, but does not currently expose a full memory browser/editor surface

## Gotchas

- `GET /api/admin/memory-stats` is observability, not the same as user memory stats
- extraction is eventual/background, not immediate at response time
- some schema fields still exist for compatibility/history but are not active UI product metrics
- SQLAlchemy metadata naming uses `meta` in places to avoid collisions with framework metadata

## Active vs Compatibility

### Active

- short-term persistence/context
- semantic extraction and retrieval
- episodic summarization and retrieval
- procedural retrieval
- learning-pipeline procedural writeback
- canonical `/api/memory/*` routes

### Compatibility / Partial

- deprecated `/api/chat/memory/*` routes
- conversation-text-based procedural extraction inside the chat memory path
- limited/no dedicated user-facing memory management UI
