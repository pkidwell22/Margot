# Ticket: Scroll Position Restoration in Conversation Sidebar

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 1-1.5 hours  
**Assignee**: TBD  
**Depends On**: None (but should ship with or after CONVERSATION-ACCORDION-001), CONVERSATION-STATE-CONSISTENCY-001

---

## Problem

When a user clicks on a conversation in the sidebar, navigates into it, and then returns to the sidebar (or the sidebar remains visible on desktop), the scroll position resets to the top of the list. This forces users to scroll back down to where they were, which becomes increasingly painful as the conversation list grows with pagination and accordion groups.

This is the kind of issue that's invisible when it works and infuriating when it doesn't.

## Solution

Save the sidebar scroll offset before navigating into a conversation and restore it when the user returns or when the sidebar re-renders. On desktop (where the sidebar is always visible), this means preserving scroll position across conversation selection changes. On iOS, this means restoring position when popping back from the chat view.

---

## Implementation

### Desktop (React/Tauri)

**File**: `margot-ui/src/components/ConversationList.tsx`

Use a ref to track scroll position and restore it after re-renders:

```typescript
import { useRef, useEffect, useCallback } from 'react';

const scrollContainerRef = useRef<HTMLDivElement>(null);
const savedScrollTop = useRef<number>(0);

// Save scroll position on scroll
const handleScroll = useCallback(() => {
  if (scrollContainerRef.current) {
    savedScrollTop.current = scrollContainerRef.current.scrollTop;
  }
}, []);

// Restore after conversations array changes (e.g., load more, accordion toggle)
useEffect(() => {
  if (scrollContainerRef.current && savedScrollTop.current > 0) {
    scrollContainerRef.current.scrollTop = savedScrollTop.current;
  }
}, [conversations.length]);

// In JSX:
<div
  ref={scrollContainerRef}
  className="conversation-list-scroll"
  onScroll={handleScroll}
>
  {/* accordion sections */}
</div>
```

**Key behaviors:**
- Scroll position preserved when selecting different conversations
- Scroll position preserved when Load More appends conversations
- Scroll position preserved when accordion sections expand/collapse
- Scroll position resets to top ONLY on: new conversation created, explicit refresh, search activated

### iOS (SwiftUI)

SwiftUI's `NavigationStack` with `List` generally preserves scroll position when popping back from a detail view. Verify this works correctly with the conversation list. If not, use `ScrollViewReader` with a saved anchor:

```swift
@State private var scrollTarget: String? = nil

ScrollViewReader { proxy in
    List(conversations) { conversation in
        ConversationRow(conversation: conversation)
            .id(conversation.id)
            .onTapGesture {
                scrollTarget = conversation.id
                // navigate to conversation
            }
    }
    .onAppear {
        if let target = scrollTarget {
            proxy.scrollTo(target, anchor: .center)
        }
    }
}
```

---

## Edge Cases

- **Load More**: After appending conversations, scroll position should NOT jump. The scroll container should stay in place while new items are added below.
- **Accordion expand**: Expanding a section above the current scroll position will push content down. This is expected browser behavior and acceptable — don't try to compensate for it.
- **Accordion collapse**: Collapsing a section above will pull content up. Also acceptable.
- **Search → Clear**: When clearing a search, restore the pre-search scroll position.

### Cross-Cutting Guardrails

- Scroll restoration behavior must be compatible with virtualization (`CONVERSATION-VIRTUAL-SCROLL-001.md`)
- Local scroll state semantics must align with cross-device consistency rules (`CONVERSATION-STATE-CONSISTENCY-001.md`)
- Validate behavior in matrix scenarios covering pagination + accordion + search transitions

---

## Testing Checklist

- [ ] Select conversation → scroll position unchanged in sidebar
- [ ] Load More → scroll position unchanged
- [ ] Expand accordion section below viewport → no scroll jump
- [ ] Collapse accordion section above viewport → content shifts up (expected)
- [ ] New conversation → scrolls to top (intentional reset)
- [ ] Search → clear search → previous scroll position restored
- [ ] iOS: navigate into conversation → back → scroll position preserved
- [ ] 200+ conversations: scroll to bottom → select conversation → position held

## Success Criteria

- [ ] Users never lose their place in the sidebar during normal navigation
- [ ] Load More doesn't cause scroll jumps
- [ ] Works correctly with accordion expand/collapse
- [ ] iOS navigation preserves position

---

## Related Tickets

- `CONVERSATION-ACCORDION-001.md` — Accordion makes scroll restoration more important
- `CONVERSATION-PAGINATION-001.md` — Load More must not disrupt scroll position
- `CONVERSATION-VIRTUAL-SCROLL-001.md` — Virtual scrolling has its own scroll restoration mechanisms
- `CONVERSATION-STATE-CONSISTENCY-001.md`
- `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
