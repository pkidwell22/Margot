# Ticket: Implement Conversation Pagination (Proper Fix)

**Status**: Ready for Implementation  
**Priority**: Medium  
**Estimated Time**: 2-3 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-LIMIT-001 (optional — can implement independently), CONVERSATION-API-CONTRACT-001, CONVERSATION-DATABASE-INDEXING-001, CONVERSATION-PAGINATION-MIGRATION-001

---

## Problem

The current conversation list is limited to 50 conversations (or 100 after quick fix). Users with extensive conversation history cannot access older conversations. The backend API already supports pagination, but the frontend does not utilize it.

## Root Cause

- Frontend only fetches page 1 with a fixed limit (see `conversationStore.ts` line ~133)
- No mechanism to load additional pages
- `has_more` field from `ConversationListResponse` is returned by the backend but completely ignored by the frontend
- No pagination state exists in the Zustand store (no `currentPage`, `hasMore`, `isLoadingMore`)

## Solution

Implement proper pagination with a "Load More" button at the bottom of the conversation sidebar.

---

## Codebase Audit Findings

### What already exists (no changes needed)

**Backend pagination is fully implemented:**
- `routers/conversations.py` accepts `page` (1-indexed) and `limit` (1-100) query params
- `conversation_service.py` implements offset-based pagination: `offset = (page - 1) * limit`
- Response model `ConversationListResponse` returns: `conversations`, `total`, `page`, `limit`, `has_more`
- No backend changes required

**Frontend API client supports pagination:**
- `conversationsApi.ts` → `fetchConversations(page, limit, sort, pinnedOnly)` already accepts page/limit params
- `ConversationListResponse` type already includes `has_more: boolean` and `total: number`

### What needs to change

**conversationStore.ts** — Zustand store needs:
- New state: `hasMore`, `currentPage`, `isLoadingMore`
- New action: `loadMoreConversations()`
- Modified `loadConversations()` to track `hasMore` and reset page to 1
- Cache behavior: `loadMoreConversations` should append (not replace) and NOT reset the 5-minute cache TTL
- Persist config: currently only persists `currentId` — no changes needed for pagination state

**ConversationList.tsx** — needs Load More button:
- Currently receives conversations as props from App.tsx
- Currently renders 6 hardcoded groups via `dateGrouping.ts`: Today, Pinned, Yesterday, Last 7 days, Last 30 days, Older
- Load More button should appear after the last group ("Older")
- Must handle: loading state, disabled during fetch, hidden when `hasMore=false`

**App.tsx** — may need to pass new props:
- Currently passes: `conversations`, `currentId`, `onSelect`, `onDelete`, `onPin`, `onEdit`, `onExport`, `recordingConversationId`, `loading`, `error`, `onRetry`, `isSearching`
- Either add `hasMore`/`isLoadingMore`/`onLoadMore` props, or have ConversationList read directly from store

### Architectural decision: Props vs Direct Store Access

**Current pattern**: App.tsx destructures store and passes props to ConversationList  
**Recommendation**: Add pagination props from App.tsx for consistency with existing pattern. ConversationList already receives `loading` and `error` as props rather than reading store directly.

---

## Implementation

### Phase 1: Update Store State and Actions

**File**: `margot-ui/src/store/conversationStore.ts`

Add to state interface:
```typescript
// Add these fields to the existing state
hasMore: boolean;        // from API response
currentPage: number;     // tracks which page we're on
isLoadingMore: boolean;  // separate from initial `loading` state
```

Add to initial state:
```typescript
hasMore: false,
currentPage: 1,
isLoadingMore: false,
```

Modify existing `loadConversations`:
```typescript
loadConversations: async (force = false) => {
  // ... existing cache check logic ...
  
  set({ loading: true, error: null });
  try {
    const response = await fetchConversations(1, 100, 'recent', false);
    set({
      conversations: response.conversations,
      loading: false,
      lastFetchedAt: Date.now(),
      hasMore: response.has_more,    // NEW: track pagination
      currentPage: 1,                // NEW: reset to page 1
      isLoadingMore: false,          // NEW: reset load more state
    });
  } catch (error) {
    set({ error: error instanceof Error ? error.message : 'Failed to load', loading: false });
  }
},
```

Add new action:
```typescript
loadMoreConversations: async () => {
  const { currentPage, hasMore, isLoadingMore } = get();
  
  // Guard: don't fetch if nothing more or already loading
  if (!hasMore || isLoadingMore) return;
  
  set({ isLoadingMore: true });
  
  try {
    const nextPage = currentPage + 1;
    const response = await fetchConversations(nextPage, 100, 'recent', false);
    
    // Deduplicate: filter out any conversations already in the list
    const existingIds = new Set(get().conversations.map(c => c.id));
    const newConversations = response.conversations.filter(c => !existingIds.has(c.id));
    
    set((state) => ({
      conversations: [...state.conversations, ...newConversations],
      hasMore: response.has_more,
      currentPage: nextPage,
      isLoadingMore: false,
      // NOTE: Do NOT update lastFetchedAt — this is not a fresh load
    }));
  } catch (error) {
    set({ 
      error: error instanceof Error ? error.message : 'Failed to load more conversations', 
      isLoadingMore: false 
    });
  }
},
```

**Important**: Do NOT persist pagination state. The `persist` middleware's `partialize` should continue to only persist `currentId`. Pagination state is transient — on next app load, we start fresh from page 1.

### Phase 2: Update App.tsx Props

**File**: `margot-ui/src/App.tsx`

Add to store destructuring (~line 37):
```typescript
const {
  conversations,
  currentId,
  loading: conversationsLoading,
  error: conversationsError,
  loadConversations,
  togglePin,
  deleteConversation,
  editTitle,
  setCurrentId,
  hasMore,              // NEW
  isLoadingMore,        // NEW
  loadMoreConversations // NEW
} = useConversationStore();
```

Add props to ConversationList (~line 517):
```typescript
<ConversationList
  conversations={hasQuery ? searchResults : conversations.filter(c => !pinnedOnly || c.is_pinned)}
  currentId={currentId}
  onSelect={handleSelectConversation}
  onDelete={handleDeleteClick}
  onPin={handleTogglePin}
  onEdit={handleEditTitle}
  onExport={handleExportClick}
  recordingConversationId={teachRecording.active ? teachRecording.conversationId : null}
  loading={hasQuery ? isSearchingConversations : conversationsLoading}
  error={conversationsError}
  onRetry={() => loadConversations(true)}
  isSearching={hasQuery}
  hasMore={hasQuery ? false : hasMore}           // NEW: hide during search
  isLoadingMore={isLoadingMore}                   // NEW
  onLoadMore={loadMoreConversations}              // NEW
/>
```

### Phase 3: Update ConversationList Component

**File**: `margot-ui/src/components/ConversationList.tsx`

Add to props interface:
```typescript
interface ConversationListProps {
  // ... existing props ...
  hasMore?: boolean;
  isLoadingMore?: boolean;
  onLoadMore?: () => void;
}
```

Add Load More button after the last conversation group (after the "Older" section, ~line 120):
```typescript
{/* Load More Button - appears after all groups */}
{hasMore && onLoadMore && (
  <div className="load-more-container">
    <button
      onClick={onLoadMore}
      disabled={isLoadingMore}
      className="load-more-button"
      aria-label="Load older conversations"
    >
      {isLoadingMore ? (
        <>
          <span className="load-more-spinner" />
          Loading...
        </>
      ) : (
        'Load More Conversations'
      )}
    </button>
  </div>
)}
```

### Phase 4: Add Styles

Add to existing conversation list CSS (likely in ConversationList.tsx's associated styles or a global CSS file):

```css
.load-more-container {
  padding: 8px 12px 16px;
}

.load-more-button {
  width: 100%;
  padding: 10px 16px;
  background: transparent;
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 8px;
  color: rgba(255, 255, 255, 0.6);
  cursor: pointer;
  font-size: 13px;
  transition: all 0.2s;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.load-more-button:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.85);
  border-color: rgba(255, 255, 255, 0.25);
}

.load-more-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.load-more-spinner {
  display: inline-block;
  width: 14px;
  height: 14px;
  border: 2px solid rgba(255, 255, 255, 0.2);
  border-top-color: rgba(255, 255, 255, 0.7);
  border-radius: 50%;
  animation: load-more-spin 0.7s linear infinite;
}

@keyframes load-more-spin {
  to { transform: rotate(360deg); }
}
```

---

## Edge Cases & Error Handling

### Deduplication
Conversations may appear in multiple pages if new messages arrive between page fetches (a conversation moves to page 1 while we're loading page 2). The `loadMoreConversations` implementation above handles this by filtering out existing IDs before appending.

### Search interaction
When `hasQuery` is true (user is searching), we hide the Load More button (`hasMore={hasQuery ? false : hasMore}`). Search uses a separate `useConversationSearch` hook and endpoint (`/conversations/search`), which is independent of pagination.

### Cache TTL interaction
The 5-minute cache in `conversationStore.ts` (via `lastFetchedAt`) only applies to the initial `loadConversations()` call. `loadMoreConversations()` should NOT update `lastFetchedAt` — it's an append operation, not a refresh. If the cache expires and `loadConversations(true)` is called, it resets to page 1 and replaces all conversations (fresh load).

### Error recovery on load more failure
If `loadMoreConversations` fails, it sets `isLoadingMore: false` and puts the error in state, but does NOT modify `currentPage` or `conversations`. The user can retry by clicking Load More again (same page will be fetched).

### Optimistic updates after loading more
Existing optimistic updates for pin/delete/edit operate on the `conversations` array by ID. These will continue to work correctly after loading more pages since they use `state.conversations.filter()` or `.map()` patterns.

### New conversation while paginated
When a new conversation is created, `handleConversationUpdate` in App.tsx calls `loadConversations(true)` which resets to page 1 with fresh data. This is correct behavior — the new conversation will appear at the top.

---

## Testing Checklist

### Basic Pagination
- [ ] Load app with user having >100 conversations
- [ ] Verify first 100 load initially (after LIMIT-001 fix, or 50 without it)
- [ ] Load More button visible when `has_more` is true
- [ ] Click Load More → next page loads and appends
- [ ] Continue clicking until no more available
- [ ] Load More button disappears when `has_more: false`

### Loading States
- [ ] Spinner appears in button during fetch
- [ ] Button disabled during fetch (prevent double-click)
- [ ] Initial loading state (full list spinner) separate from load-more state

### Edge Cases
- [ ] Test with exactly 100 conversations (Load More should show if backend returns `has_more: true`)
- [ ] Test with 101 conversations (Load More loads 1 more)
- [ ] Rapid clicking Load More — no duplicate conversations appear
- [ ] Load more fails → error shown, can retry
- [ ] Search active → Load More hidden
- [ ] Filter by pinned → Load More hidden (pinned is client-side filter)

### Integration with Existing Features
- [ ] Search works after loading more pages
- [ ] Pin/unpin works on conversations from page 2+
- [ ] Delete works on conversations from page 2+
- [ ] Edit title works on conversations from page 2+
- [ ] Export works on conversations from page 2+
- [ ] New conversation creation resets to page 1 (fresh load)
- [ ] 5-minute cache expiry triggers fresh load (resets pagination)
- [ ] Sidebar scrolling smooth with 200+ conversations

### Date Grouping
- [ ] Conversations from later pages sort into correct date groups (Today, Yesterday, Last 7 days, Last 30 days, Older)
- [ ] Group counts update when more conversations load
- [ ] dateGrouping.ts handles mixed-page data correctly

### Performance
- [ ] No lag when loading additional pages
- [ ] Memory usage reasonable with 300+ conversations
- [ ] Initial load time unchanged
- [ ] Scroll position maintained when new conversations appended

---

## Success Criteria

- [ ] Users can access all conversations regardless of count
- [ ] Load More button provides clear, intuitive pagination
- [ ] Loading states provide clear feedback
- [ ] No duplicate conversations loaded (deduplication works)
- [ ] Works with all existing features (search, pin, delete, edit, export)
- [ ] Follows existing architectural patterns (props from App.tsx, Zustand store)

---

## Implementation Notes

### Why "Load More" over Infinite Scroll
- Explicit user control (better for accessibility)
- Simpler implementation — no IntersectionObserver needed
- Prevents accidental loading of hundreds of conversations
- Consistent with sidebar UX conventions
- If infinite scroll is desired later, it's an additive change on top of this foundation

### Page size recommendation
Keep at 100 (matching LIMIT-001) for fewer round trips. Backend max is 100. If 100 feels too large for append operations, reduce to 50 per page.

### No backend changes required
The backend already fully supports: page (1-indexed), limit (1-100), sort, pinned_only. Response includes `has_more`, `total`, `page`, `limit`.

---

## Future Enhancements

1. **Virtual Scrolling**: For users with 1000+ conversations (react-window or react-virtuoso)
2. **Cursor-based Pagination**: More reliable than offset-based for frequently-updated lists (backend change required)
3. **Preloading**: Anticipate next page when user scrolls near bottom
4. **Infinite Scroll Option**: Add IntersectionObserver on top of this Load More foundation
5. **"Showing X of Y" Counter**: Display total count from API response

## Cross-Cutting Guardrails

- Pagination response and sort semantics must align with `CONVERSATION-API-CONTRACT-001.md`
- Query/index requirements must align with `CONVERSATION-DATABASE-INDEXING-001.md`
- Offset->cursor rollout behavior must align with `CONVERSATION-PAGINATION-MIGRATION-001.md`
- Cross-feature validation must align with `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`

---

## Related Tickets

- `CONVERSATION-LIMIT-001.md` — Quick fix to increase limit to 100
- `CONVERSATION-ACCORDION-001.md` — Monthly accordion groups (builds on top of this pagination)
- `CONVERSATION-CURSOR-PAGINATION-001.md`
- `CONVERSATION-API-CONTRACT-001.md`
- `CONVERSATION-DATABASE-INDEXING-001.md`
- `CONVERSATION-PAGINATION-MIGRATION-001.md`
- `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
