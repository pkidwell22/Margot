# Conversations Runbook

## Purpose

Operate and troubleshoot conversation persistence, conversation list behavior, message pagination, and reload-time trace hydration.

## Canonical Files

- `margot-backend/app/routers/conversations.py`
- `margot-backend/app/services/conversation_service.py`
- `margot-backend/app/routers/chat.py`
- `margot-backend/app/services/memory/short_term.py`
- `margot-ui/src/store/conversationStore.ts`
- `margot-ui/src/services/conversationsApi.ts`
- `margot-ui/src/hooks/useChat.ts`
- `margot-ui/src/utils/turnAdapter.ts`
- `margot-ui/src/utils/deserializePersistedParts.ts`
- `IOS-APP/Margot/ViewModels/ConversationListViewModel.swift`

## Important Rules

- current cross-client user identity is canonicalized through `GET /api/conversations/resolve-user-id`
- conversation persistence is active even when broader memory concerns are not the immediate focus
- traces reload from assistant message metadata, not from a separate public trace endpoint
- reloaded conversations can differ slightly from live trace presentation

## Core Endpoints

### Identity / Canonical User

```bash
curl "http://127.0.0.1:8000/api/conversations/resolve-user-id?candidate_user_id=<USER_ID>"
```

### List conversations

```bash
curl "http://127.0.0.1:8000/api/conversations?user_id=<USER_ID>&limit=20"
```

### Search conversations

```bash
curl "http://127.0.0.1:8000/api/conversations/search?user_id=<USER_ID>&q=pagespeed&limit=20"
```

### Get one conversation

```bash
curl "http://127.0.0.1:8000/api/conversations/<CONVERSATION_ID>?user_id=<USER_ID>"
```

### Get conversation messages

```bash
curl "http://127.0.0.1:8000/api/conversations/<CONVERSATION_ID>/messages?user_id=<USER_ID>&limit=50"
```

### Load older messages before a cursor

```bash
curl "http://127.0.0.1:8000/api/conversations/<CONVERSATION_ID>/messages?user_id=<USER_ID>&limit=50&before=<ISO_TIMESTAMP>"
```

### Export one conversation

```bash
curl "http://127.0.0.1:8000/api/conversations/<CONVERSATION_ID>/export?user_id=<USER_ID>&format=markdown"
```

### Update one conversation

```bash
curl -X PATCH "http://127.0.0.1:8000/api/conversations/<CONVERSATION_ID>?user_id=<USER_ID>" \
  -H "Content-Type: application/json" \
  -d '{"title":"New Title","is_pinned":true}'
```

### Delete one conversation

```bash
curl -X DELETE "http://127.0.0.1:8000/api/conversations/<CONVERSATION_ID>?user_id=<USER_ID>"
```

## Bulk Operations

### Bulk delete

```bash
curl -X DELETE "http://127.0.0.1:8000/api/conversations/bulk?user_id=<USER_ID>" \
  -H "Content-Type: application/json" \
  -d '{"ids":["<ID1>","<ID2>"]}'
```

### Bulk export

```bash
curl -X POST "http://127.0.0.1:8000/api/conversations/bulk-export?user_id=<USER_ID>" \
  -H "Content-Type: application/json" \
  -d '{"ids":["<ID1>","<ID2>"],"format":"markdown"}'
```

### Reorder pins

```bash
curl -X PATCH "http://127.0.0.1:8000/api/conversations/reorder-pins?user_id=<USER_ID>" \
  -H "Content-Type: application/json" \
  -d '{"ordered_ids":["<PINNED_ID1>","<PINNED_ID2>"]}'
```

## Title Repair / Backfill

### Generate one title

```bash
curl -X POST "http://127.0.0.1:8000/api/conversations/<CONVERSATION_ID>/generate-title"
```

### Retitle recent conversations

```bash
curl -X POST "http://127.0.0.1:8000/api/conversations/retitle-recent?user_id=<USER_ID>&days=30&limit=100"
```

## Common Checks

### Conversation saved but trace looks different after reload

Expected in some cases. Live trace rendering and reloaded trace hydration are not yet a perfectly unified path.

### Delete removed the thread but some memories remain

Possible by design. Semantic memories can be unlinked from `source_conversation_id` rather than fully deleted.

### Client conversation ID changed after send

Expected if the client started with a local placeholder and the backend reconciled it.

## Troubleshooting Checklist

1. confirm the correct canonical `user_id`
2. confirm the conversation exists in `/api/conversations`
3. inspect `/messages` for assistant metadata and persisted trace payloads
4. remember that reload-time trace hydration is adapter-based on web
5. test both live stream behavior and post-reload behavior before concluding persistence is broken

## Legacy Warning

- deprecated conversation compatibility routes still exist in `margot-backend/app/routers/chat.py`
- use `margot-backend/app/routers/conversations.py` as the operational surface
