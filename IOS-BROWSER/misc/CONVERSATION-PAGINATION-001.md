# Ticket: Implement Conversation Pagination (Proper Fix)

**Status**: Ready for Implementation  
**Priority**: Medium  
**Estimated Time**: 2-3 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-LIMIT-001 (optional - can implement independently)

---

## Problem

The current conversation list is limited to 50 conversations (or 100 after quick fix). Users with extensive conversation history cannot access older conversations. The backend API supports pagination, but the frontend does not utilize it.

## Root Cause

- Frontend only fetches page 1 with a fixed limit
- No mechanism to load additional pages
- `has_more` flag from API response is ignored

## Solution

Implement proper pagination with "Load More" button or infinite scroll in the conversation sidebar.

---

## Implementation

### Phase 1: Update Types

**File**: `margot-ui/src/types.ts`

Add pagination state to types:
```typescript
export interface ConversationListState {
  conversations: Conversation[];
  isLoading: boolean;
  error: string | null;
  hasMore: boolean;        // NEW
  currentPage: number;     // NEW
  totalCount: number;      // NEW (optional)
}
```

### Phase 2: Update API Service

**File**: `margot-ui/src/services/conversationsApi.ts`

Add `loadMore` parameter support:
```typescript
export interface FetchConversationsOptions {
  page?: number;
  limit?: number;
  sort?: 'recent' | 'created' | 'pinned';
  pinnedOnly?: boolean;
  append?: boolean;  // NEW - whether to append or replace results
}

export async function fetchConversations(
  options: FetchConversationsOptions = {}
): Promise<ConversationListResponse> {
  const { 
    page = 1, 
    limit = 50,  // Keep at 50 for pagination chunks
    sort = 'recent', 
    pinnedOnly = false 
  } = options;
  
  // ... existing implementation
}
```

### Phase 3: Update Store

**File**: `margot-ui/src/store/conversationStore.ts`

Add pagination state and actions:
```typescript
interface ConversationState {
  conversations: Conversation[];
  isLoading: boolean;
  error: string | null;
  hasMore: boolean;
  currentPage: number;
  isLoadingMore: boolean;  // Separate from initial load
}

interface ConversationActions {
  loadConversations: (force?: boolean) => Promise<void>;
  loadMoreConversations: () => Promise<void>;  // NEW
  // ... existing actions
}

// Implementation
loadMoreConversations: async () => {
  const { currentPage, hasMore, isLoadingMore } = get();
  
  if (!hasMore || isLoadingMore) return;
  
  set({ isLoadingMore: true });
  
  try {
    const nextPage = currentPage + 1;
    const response = await fetchConversations({
      page: nextPage,
      limit: 50,
      sort: 'recent',
      pinnedOnly: false
    });
    
    set((state) => ({
      conversations: [...state.conversations, ...response.conversations],
      hasMore: response.has_more,
      currentPage: nextPage,
      isLoadingMore: false,
    }));
  } catch (error) {
    set({ 
      error: error instanceof Error ? error.message : 'Failed to load more', 
      isLoadingMore: false 
    });
  }
}
```

### Phase 4: Update ConversationList Component

**File**: `margot-ui/src/components/ConversationList.tsx`

Add "Load More" button at bottom of list:
```typescript
// Add to component props or use from store
const { 
  conversations, 
  isLoading, 
  hasMore, 
  isLoadingMore, 
  loadMoreConversations 
} = useConversationStore();

// In render, at bottom of conversation list:
{hasMore && (
  <button
    onClick={loadMoreConversations}
    disabled={isLoadingMore}
    className="load-more-button"
    aria-label="Load older conversations"
  >
    {isLoadingMore ? (
      <>
        <span className="spinner" />
        Loading...
      </>
    ) : (
      'Load More Conversations'
    )}
  </button>
)}
```

Add CSS styling:
```css
.load-more-button {
  width: 100%;
  padding: 12px;
  background: transparent;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 8px;
  color: rgba(255, 255, 255, 0.7);
  cursor: pointer;
  margin-top: 8px;
  transition: all 0.2s;
}

.load-more-button:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.1);
  color: white;
}

.load-more-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
```

### Phase 5: Alternative - Infinite Scroll (Optional)

If preferred over "Load More" button, implement intersection observer:

```typescript
// Add to ConversationList.tsx
import { useEffect, useRef } from 'react';

const observerRef = useRef<IntersectionObserver | null>(null);
const loadMoreRef = useRef<HTMLDivElement>(null);

useEffect(() => {
  if (!loadMoreRef.current || !hasMore) return;
  
  observerRef.current = new IntersectionObserver(
    (entries) => {
      if (entries[0].isIntersecting && !isLoadingMore) {
        loadMoreConversations();
      }
    },
    { threshold: 0.5 }
  );
  
  observerRef.current.observe(loadMoreRef.current);
  
  return () => observerRef.current?.disconnect();
}, [hasMore, isLoadingMore]);

// In render, at bottom:
{hasMore && <div ref={loadMoreRef} style={{ height: '20px' }} />}
```

---

## Testing Checklist

### Basic Pagination
- [ ] Load app with user having >50 conversations
- [ ] Verify only first 50 load initially
- [ ] Click "Load More" - verify next 50 load
- [ ] Verify conversations append to list (not replace)
- [ ] Continue until no more available
- [ ] Verify "Load More" button disappears when `hasMore: false`

### Edge Cases
- [ ] Test with exactly 50 conversations (should not show button)
- [ ] Test with 51 conversations (should show button, load 1 more)
- [ ] Test rapid clicking "Load More" (should not duplicate requests)
- [ ] Test error handling when load more fails
- [ ] Test with slow network (loading spinner appears)

### Integration
- [ ] Search works with paginated results
- [ ] Pinning/unpinning works after loading more
- [ ] Deleting conversation updates list correctly
- [ ] New conversation creation shows at top
- [ ] Sidebar scrolling remains smooth

### Performance
- [ ] No lag when loading additional pages
- [ ] Memory usage remains reasonable with 200+ conversations
- [ ] Initial load time unchanged

---

## Success Criteria

- [ ] Users can access all conversations regardless of count
- [ ] Pagination is smooth and intuitive
- [ ] Loading states provide clear feedback
- [ ] No duplicate conversations loaded
- [ ] Works with existing features (search, pin, delete)
- [ ] Responsive design maintained

---

## Implementation Notes

### Which Pagination Style?

**Option A: "Load More" Button** (Recommended)
- Pro: Explicit user control
- Pro: Better for accessibility
- Pro: Easier to implement
- Con: Requires manual click

**Option B: Infinite Scroll**
- Pro: Smoother UX
- Pro: No user action required
- Con: Harder to implement accessible
- Con: Can cause performance issues with huge lists

### Backend API Behavior

The backend already supports pagination:
- `page`: 1-indexed page number
- `limit`: Items per page (max 100)
- Returns: `conversations`, `total`, `page`, `limit`, `has_more`

No backend changes required!

### Performance Considerations

- Keep chunk size at 50 for balance
- Consider virtual scrolling if user has 500+ conversations
- Add debounce to scroll handler (if using infinite scroll)
- Consider caching loaded pages in memory

---

## Future Enhancements

1. **Virtual Scrolling**: For users with 1000+ conversations
2. **Date-based Pagination**: Jump to specific time period
3. **Search with Pagination**: Backend search across all conversations
4. **Preloading**: Anticipate and preload next page
5. **Offline Support**: Cache conversations in localStorage/indexedDB

---

## Related Tickets

- `CONVERSATION-LIMIT-001.md` - Quick fix to increase limit to 100
- Can implement this ticket independently or after the quick fix
