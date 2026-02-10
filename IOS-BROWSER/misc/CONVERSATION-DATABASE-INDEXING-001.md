# Ticket: Conversation DB Indexing and Query Guarantees

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 2-3 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-API-CONTRACT-001

---

## Problem

Upcoming features rely on deterministic ordering and frequent list updates (cursor pagination, pin reorder, bulk operations). Without proper indexes and query guarantees, these features can be slow and produce unstable page boundaries.

## Solution

Add and verify indexes aligned to production query patterns, and codify query order guarantees used by both desktop and iOS clients.

---

## Required Indexes (minimum)

### Recency list and cursor pagination

Support:
- `WHERE user_id = :user_id`
- `ORDER BY last_message_at DESC, id DESC`

Suggested index:
```sql
CREATE INDEX IF NOT EXISTS idx_conversations_user_last_message_id
ON conversations (user_id, last_message_at DESC, id DESC);
```

### Pinned ordering

Support:
- pinned section sorting by `pin_order ASC NULLS LAST`
- fallback by recency when needed

Suggested index:
```sql
CREATE INDEX IF NOT EXISTS idx_conversations_user_pinned_pin_order
ON conversations (user_id, is_pinned, pin_order ASC, last_message_at DESC, id DESC);
```

### Bulk operations lookup

Support:
- `WHERE user_id = :user_id AND id IN (...)`

Primary key on `id` exists, but verify query plan under user-scope filter.

---

## Query Guarantees

- Cursor and offset list queries must share the same deterministic ordering.
- Tie-breaker by `id DESC` is mandatory in SQL order clauses.
- Pin reorder updates must be transactional.

---

## Testing Checklist

- [ ] `EXPLAIN ANALYZE` confirms index usage for list queries
- [ ] Cursor query performance remains stable with 10k+ conversations
- [ ] Pin reorder endpoint updates are transactional and ordered correctly
- [ ] No ordering drift across repeated list calls

## Success Criteria

- [ ] List endpoints are deterministic and performant under realistic data volume
- [ ] Cursor pagination and pin reorder queries are index-backed
- [ ] Production query latency remains acceptable as history grows

---

## Related Tickets

- `CONVERSATION-API-CONTRACT-001.md`
- `CONVERSATION-PAGINATION-001.md`
- `CONVERSATION-CURSOR-PAGINATION-001.md`
- `CONVERSATION-PIN-REORDER-001.md`
