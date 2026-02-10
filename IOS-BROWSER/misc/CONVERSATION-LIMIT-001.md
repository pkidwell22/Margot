# Ticket: Increase Conversation List Limit (Quick Fix)

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 15 minutes  
**Assignee**: TBD  
**Depends On**: CONVERSATION-DONE-AUDIT-001

---

## Problem

The desktop app frontend is hardcoded to only fetch 50 conversations maximum from the API. For users with high conversation volume (e.g., 50+ conversations in 2 days), this means older conversations are not visible in the sidebar, even though they exist in the database.

## Root Cause

Three frontend files hardcode `limit: 50` when calling the conversations API:
- `src/services/conversationsApi.ts` (line ~11, default parameter)
- `src/store/conversationStore.ts` (line ~133, `fetchConversations(1, 50, 'recent', false)`)
- `src/hooks/useConversations.ts` (line ~30, `fetchConversations(1, 50, 'recent', false)`)

The backend supports up to 100 conversations per request, validated via FastAPI Query parameter in `margot-backend/app/routers/conversations.py` (line ~77: `limit: int = Query(default=50, ge=1, le=100)`).

---

## Implementation

### Step 1: Update API Service Default
**File**: `margot-ui/src/services/conversationsApi.ts`

```typescript
// Change default parameter from:
limit: number = 50,
// To:
limit: number = 100,
```

### Step 2: Update Store
**File**: `margot-ui/src/store/conversationStore.ts`

```typescript
// In loadConversations method, change from:
const response = await fetchConversations(1, 50, 'recent', false);
// To:
const response = await fetchConversations(1, 100, 'recent', false);
```

### Step 3: Update Hook
**File**: `margot-ui/src/hooks/useConversations.ts`

```typescript
// In loadConversations, change from:
const response = await fetchConversations(1, 50, 'recent', false);
// To:
const response = await fetchConversations(1, 100, 'recent', false);
```

---

## Codebase Context (from audit)

### How conversations flow through the system
1. **App.tsx** uses `useConversationStore()` — the Zustand store is the primary data source
2. **Store** calls `fetchConversations()` from `conversationsApi.ts` with hardcoded params
3. **API response** returns `ConversationListResponse` which includes `has_more: boolean` — currently ignored
4. **ConversationList.tsx** receives conversations as props from App.tsx: `conversations={hasQuery ? searchResults : conversations.filter(c => !pinnedOnly || c.is_pinned)}`
5. **dateGrouping.ts** groups conversations client-side into 6 hardcoded groups: Today, Pinned, Yesterday, Last 7 days, Last 30 days, Older

### Store architecture
- Zustand store with 5-minute cache TTL (`lastFetchedAt` comparison)
- Optimistic updates for pin/delete/edit operations
- `localStorage` persistence for `currentId` only (no conversation data cached locally)
- `loadConversations(force?: boolean)` skips fetch if cache is fresh unless `force=true`

### Backend validation
- `routers/conversations.py` enforces `le=100` on the limit parameter — **100 is the hard ceiling without backend changes**
- Backend pagination is offset-based: `offset = (page - 1) * limit`
- Response includes: `conversations`, `total`, `page`, `limit`, `has_more`

### Known issue: Pinned rendering order
`ConversationList.tsx` renders groups in this order: Today (lines ~88-97), then Pinned (lines ~80-87). UX convention suggests Pinned should render first. This is a pre-existing bug, not in scope for this ticket but worth noting.

---

## Testing Checklist

- [ ] Load desktop app and verify sidebar shows conversations
- [ ] Verify conversations older than 2 days appear
- [ ] Test with user account that has 75+ conversations
- [ ] Verify no console errors
- [ ] Test search functionality still works (separate `useConversationSearch` hook)
- [ ] Test pinning/unpinning conversations (optimistic updates in store)
- [ ] Verify 5-minute cache TTL still works (conversations refresh after 5 min)
- [ ] Check initial load performance with 100 items (should be negligible impact)

---

## Success Criteria

- [ ] Desktop app displays up to 100 most recent conversations
- [ ] Users can see conversations going back further than 2 days
- [ ] All existing functionality (search, pin, delete, edit title, export) works normally
- [ ] No performance degradation with 100 items
- [ ] `has_more` field still returned correctly by backend (true if total > 100)

---

## Notes

- **Temporary fix** — see `CONVERSATION-PAGINATION-001.md` for proper long-term solution with Load More button
- Backend max is 100, so this is the highest we can go without pagination
- If users have >100 conversations, older ones will still be hidden (requires pagination)
- No database changes required
- No backend changes required
- The `useConversations.ts` hook appears to be a secondary/legacy path — the Zustand store in `conversationStore.ts` is what App.tsx actually uses. Both should be updated for consistency.

### Cross-Cutting Guardrails

- Run done-audit first to avoid re-implementing if this quick fix is already shipped
- Treat this ticket as temporary and keep migration path aligned with `CONVERSATION-PAGINATION-001.md`

---

## Related Tickets

- `CONVERSATION-PAGINATION-001.md`
- `CONVERSATION-DONE-AUDIT-001.md`
