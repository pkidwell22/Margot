# Ticket: Cursor-Based Pagination (Backend)

**Status**: Backlog  
**Priority**: Low  
**Estimated Time**: 3-4 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-PAGINATION-001 (offset-based pagination must be live first)

---

## Problem

The current offset-based pagination (`page` + `limit`) has a known race condition: if a new conversation is created between page fetches, items shift and the user either sees a duplicate or misses a conversation. The frontend deduplication logic in PAGINATION-001 mitigates this, but doesn't prevent missed items.

Cursor-based (keyset) pagination eliminates this entirely by using a stable cursor (typically the `last_message_at` timestamp + `id` of the last item) instead of a numeric offset.

## Solution

Add cursor-based pagination as an alternative to offset-based. Keep offset-based for backward compatibility; frontend migrates to cursor-based once available.

## Implementation Notes

### Backend

**New query parameter**: `cursor: Optional[str]` — base64-encoded `{last_message_at}_{id}` of the last item from the previous page.

**SQL change**: Instead of `OFFSET (page-1) * limit`, use:
```sql
WHERE (last_message_at, id) < (:cursor_timestamp, :cursor_id)
ORDER BY last_message_at DESC, id DESC
LIMIT :limit
```

**Response**: Include `next_cursor: Optional[str]` in `ConversationListResponse` alongside existing `has_more`.

### Frontend

Replace `currentPage` tracking with `nextCursor: string | null` in the Zustand store. `loadMoreConversations()` passes the cursor instead of computing a page number.

### Backward Compatibility

- Keep existing `page`/`limit` params working (don't break iOS or any other clients)
- Add `cursor` as optional alternative — if provided, `page` is ignored
- Return both `has_more` and `next_cursor` in response

---

## Testing Checklist

- [ ] Cursor-based fetch returns correct conversations
- [ ] No duplicates or gaps when new conversations arrive between fetches
- [ ] Offset-based pagination still works (backward compat)
- [ ] `next_cursor` is null when no more results
- [ ] Cursor is stable across identical requests (deterministic encoding)

## Related Tickets

- `CONVERSATION-PAGINATION-001.md` — Offset-based pagination (current implementation)
