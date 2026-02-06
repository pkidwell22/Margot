# Ticket: Increase Conversation List Limit (Quick Fix)

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 15 minutes  
**Assignee**: TBD

---

## Problem

The desktop app frontend is hardcoded to only fetch 50 conversations maximum from the API. For users with high conversation volume (e.g., 50+ conversations in 2 days), this means older conversations are not visible in the sidebar, even though they exist in the database.

## Root Cause

Three frontend files hardcode `limit: 50` when calling the conversations API:
- `src/services/conversationsApi.ts`
- `src/store/conversationStore.ts`
- `src/hooks/useConversations.ts`

The backend supports up to 100 conversations per request (validated max), so we're not using the full capacity.

---

## Implementation

### Step 1: Update API Service Default
**File**: `margot-ui/src/services/conversationsApi.ts`

```typescript
// Line 11 - Change from:
limit: number = 50,
// To:
limit: number = 100,
```

### Step 2: Update Store
**File**: `margot-ui/src/store/conversationStore.ts`

```typescript
// Line 135 - Change from:
const response = await fetchConversations(1, 50, 'recent', false);
// To:
const response = await fetchConversations(1, 100, 'recent', false);
```

### Step 3: Update Hook
**File**: `margot-ui/src/hooks/useConversations.ts`

```typescript
// Line 28 - Change from:
const response = await fetchConversations(1, 50, 'recent', false);
// To:
const response = await fetchConversations(1, 100, 'recent', false);
```

---

## Testing Checklist

- [ ] Load desktop app and verify sidebar shows conversations
- [ ] Verify conversations older than 2 days appear
- [ ] Test with user account that has 75+ conversations
- [ ] Verify no console errors
- [ ] Test search functionality still works
- [ ] Test pinning/unpinning conversations
- [ ] Verify "Load More" functionality (if already implemented)

---

## Success Criteria

- [ ] Desktop app displays up to 100 most recent conversations
- [ ] Users can see conversations going back further than 2 days
- [ ] All existing functionality (search, pin, delete) works normally
- [ ] No performance degradation with 100 items

---

## Notes

- This is a temporary/quick fix. See ticket `CONVERSATION-PAGINATION-001.md` for the proper long-term solution.
- Backend max is 100, so this is the highest we can go without pagination.
- If users have >100 conversations, older ones will still be hidden (requires pagination).
- No database changes required.
- No API changes required.
