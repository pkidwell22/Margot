# Conversations And Persistence

## Purpose

This document maps how conversations, messages, traces, and conversation lists persist across backend, desktop/web, and iOS.

## Canonical Backend Files

### Router And Service

- `margot-backend/app/routers/conversations.py`
- `margot-backend/app/services/conversation_service.py`

### Persistence Backbone

- `margot-backend/app/services/memory/memory_manager.py`
- `margot-backend/app/services/memory/short_term.py`
- `margot-backend/app/models/memory.py`

### Chat Integration

- `margot-backend/app/routers/chat.py`

### Trace Persistence

- `margot-backend/app/services/trace.py`
- `margot-backend/app/models/trace.py`

## Active Backend Flow

1. chat runtime accepts or creates a conversation ID
2. conversation metadata is created/updated during chat execution
3. user and assistant messages are stored through the memory/short-term persistence layer
4. assistant metadata can include runtime/trace details
5. persisted traces live in message metadata rather than in a separate user-facing trace table for reload

## Canonical API Surface

- active CRUD/list/search/export lives under `/api/conversations/*`
- canonical route file: `margot-backend/app/routers/conversations.py`

## Important Invariants

- backend conversation IDs are UUIDs
- clients must accept backend reconciliation of conversation IDs when local placeholders differ
- conversation status in list views is derived from latest-message metadata and state
- preview text behavior is shaped by DB-trigger/migration logic, not just frontend assumptions

## Trace Persistence Reality

See `documentation/architecture/trace-and-reasoning.md` for the full trace architecture.

- live sessions stream trace events during execution
- persisted conversation reloads hydrate from assistant message `metadata.parts` (canonical) or `metadata.trace` (fallback)
- trace persistence is conversation-message-centered rather than a separate first-class persisted timeline system

## Desktop / Web

### Canonical Files

- `margot-ui/src/store/conversationStore.ts`
- `margot-ui/src/services/conversationsApi.ts`
- `margot-ui/src/hooks/useChat.ts`
- `margot-ui/src/utils/turnAdapter.ts`
- `margot-ui/src/utils/deserializePersistedParts.ts`

### Current Reality

- live rendering is parts-first (via partsBuilder)
- persisted/reloaded rendering uses `metadata.parts` directly (via deserializePersistedParts + turnAdapter)
- conversation UI state also persists locally for selected conversation and expansion state

### Important Seam

- true live trace/message interleaving is not fully preserved after reload
- reloaded conversations are adapted into a compatible representation rather than replaying the exact live parts stream

## iOS

### Canonical Files

- `IOS-APP/Margot/ViewModels/ChatViewModel.swift`
- `IOS-APP/Margot/ViewModels/ConversationListViewModel.swift`
- `IOS-APP/Margot/Services/APIClient.swift`
- `IOS-APP/Margot/Models/Conversation.swift`
- `IOS-APP/Margot/Models/Message.swift`
- `IOS-APP/Margot/Models/TraceModels.swift`

### Current Reality

- iOS builds live traces locally from SSE events during streaming
- reloaded conversations decode persisted backend message/trace metadata
- live and reloaded trace fidelity can therefore differ slightly in shape

## User Identity Coupling

- desktop/web and iOS both hard-lock to the same canonical user identity patterns in client code
- older docs that assume `default-user` are not the current product reality and should not guide new work

## Gotchas

- deprecated conversation compatibility routes still exist in `margot-backend/app/routers/chat.py`
- web fallback from cursor pagination to offset mode exists to preserve resilience
- backend message pagination semantics are not identical to list pagination semantics
- iOS may generate local IDs for decoded messages when backend payloads do not expose stable client-facing message IDs

## Active vs Compatibility

### Active

- `/api/conversations/*` backend routes
- backend persistence through memory/short-term layers
- desktop/web live parts-first rendering
- iOS live SSE-driven chat and trace flow
- trace hydration from message metadata on reload

### Compatibility / Transitional

- iOS now decodes `metadata.parts` for completed turns and falls back to `metadata.trace` for historical messages without parts
- database `tool_calls`/`tool_results` columns still exist but unused for rendering

## Engineering Rule

When changing conversations or traces, always document whether the change affects:

- live streaming behavior
- persisted message metadata
- reload hydration behavior
- both web and iOS clients equally or only one of them
