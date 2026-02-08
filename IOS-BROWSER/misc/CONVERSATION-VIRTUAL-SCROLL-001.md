# Ticket: Virtual Scrolling for Conversation List

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 3-4 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-ACCORDION-001 (should be implemented together or immediately after)

---

## Problem

With pagination enabling 200-500+ conversations and accordion groups expanding/collapsing, the sidebar will render all conversation DOM nodes simultaneously. React rendering performance degrades noticeably around 200-300 items, causing:
- Sluggish sidebar scrolling
- Slow accordion expand/collapse
- Increased memory usage
- Slower initial render after Load More

This is not a future concern — it will be immediately noticeable once pagination is live for any active user.

## Solution

Implement virtual scrolling (windowing) using `react-virtuoso` which renders only the visible items plus a small overscan buffer. `react-virtuoso` is recommended over `react-window` because it natively supports grouped/accordion lists, variable-height items, and sticky group headers — all of which are needed for the accordion layout.

---

## Why react-virtuoso Over Alternatives

| Library | Grouped Lists | Variable Height | Sticky Headers | Accordion Support |
|---------|:---:|:---:|:---:|:---:|
| react-virtuoso | ✅ | ✅ | ✅ | ✅ (via GroupedVirtuoso) |
| react-window | ❌ | ❌ (VariableSizeList is clunky) | ❌ | ❌ |
| react-virtual (TanStack) | Partial | ✅ | Manual | Manual |

`react-virtuoso` also handles scroll restoration natively, which complements CONVERSATION-SCROLL-RESTORE-001.

---

## Implementation

### Phase 1: Install Dependency

```bash
cd margot-ui
npm install react-virtuoso
```

### Phase 2: Replace ConversationList Rendering

**File**: `margot-ui/src/components/ConversationList.tsx`

Replace the current `.map()` rendering with `GroupedVirtuoso`:

```typescript
import { GroupedVirtuoso } from 'react-virtuoso';

// Flatten accordion groups into virtuoso-compatible format
const { groupCounts, groupLabels, flatItems } = useMemo(() => {
  const groups: { label: string; items: Conversation[]; key: string }[] = [];
  
  if (grouped.pinned.length > 0) {
    groups.push({ label: `📌 Pinned (${grouped.pinned.length})`, items: grouped.pinned, key: 'pinned' });
  }
  groups.push({ label: `Last 7 Days (${grouped.last7Days.conversations.length})`, items: grouped.last7Days.conversations, key: 'last7days' });
  
  // Only include expanded month groups
  grouped.monthGroups.forEach(mg => {
    if (mg.conversations.length > 0) {
      const isExpanded = accordionState[mg.key] ?? mg.defaultExpanded;
      if (isExpanded) {
        groups.push({ label: `${mg.label} (${mg.conversations.length})`, items: mg.conversations, key: mg.key });
      } else {
        // Collapsed groups render as header-only (0 items)
        groups.push({ label: `► ${mg.label} (${mg.conversations.length})`, items: [], key: mg.key });
      }
    }
  });
  
  return {
    groupCounts: groups.map(g => g.items.length),
    groupLabels: groups.map(g => ({ label: g.label, key: g.key })),
    flatItems: groups.flatMap(g => g.items),
  };
}, [grouped, accordionState]);

// Render
<GroupedVirtuoso
  groupCounts={groupCounts}
  groupContent={(index) => (
    <div
      className="accordion-header"
      onClick={() => {
        const key = groupLabels[index].key;
        if (key !== 'pinned' && key !== 'last7days') {
          toggleAccordionSection(key);
        }
      }}
    >
      {groupLabels[index].label}
    </div>
  )}
  itemContent={(index) => (
    <ConversationItem
      conversation={flatItems[index]}
      /* ...existing props */
    />
  )}
  style={{ height: '100%' }}
  overscan={200}  // pixels of overscan for smooth scrolling
  components={{
    Footer: () => hasMore ? (
      <LoadMoreButton onClick={onLoadMore} loading={isLoadingMore} />
    ) : null,
  }}
/>
```

### Phase 3: Handle Collapsed Sections

Collapsed accordion sections need to render as clickable headers with zero items. When clicked, they expand and the `groupCounts` array updates — `react-virtuoso` handles the re-render automatically.

### Phase 4: Sticky Group Headers

`GroupedVirtuoso` supports sticky group headers by default. The current month group header stays pinned at the top while scrolling through that section's conversations. This provides orientation context in long lists.

To disable sticky headers (if it feels cluttered), pass `groupContent` without the sticky wrapper, or set CSS `position: static` on headers.

---

## iOS Considerations

SwiftUI `List` is already virtualized natively — it only renders visible cells. No changes needed on iOS for performance. However, verify that with 300+ conversations the iOS list doesn't pre-fetch all data models (only UI rendering is virtualized; data should be paginated).

---

## Performance Targets

| Metric | Before (300 items) | After (300 items) |
|--------|:---:|:---:|
| Initial render | ~200-400ms | <50ms |
| Scroll FPS | Drops to 30-40 | Steady 60 |
| DOM nodes | 300+ rows | ~20-30 visible |
| Memory (sidebar) | Growing linearly | Constant ~5MB |

---

## Testing Checklist

- [ ] 50 conversations: renders correctly, no regression
- [ ] 200 conversations: smooth scrolling at 60fps
- [ ] 500 conversations: smooth scrolling, no lag
- [ ] Accordion expand/collapse works within virtual list
- [ ] Sticky group headers appear while scrolling (if enabled)
- [ ] Scroll position preserved across conversation selection
- [ ] Load More button appears at bottom (Footer component)
- [ ] Search mode bypasses virtual list (flat list, as before)
- [ ] Pin/delete/edit work correctly within virtual list
- [ ] Conversation selection highlight works
- [ ] Keyboard navigation works (if implemented, see KEYBOARD-NAV-001)
- [ ] No flash of empty content during fast scroll

## Success Criteria

- [ ] Sidebar scrolling is smooth at 60fps with 500+ conversations
- [ ] DOM node count stays constant regardless of total conversations
- [ ] All existing functionality works (search, pin, delete, edit, export)
- [ ] Accordion expand/collapse is instant
- [ ] No visual regressions

---

## Related Tickets

- `CONVERSATION-ACCORDION-001.md` — Accordion layout is the primary driver for needing virtual scrolling
- `CONVERSATION-PAGINATION-001.md` — Pagination enables 500+ conversations, making windowing essential
- `CONVERSATION-SCROLL-RESTORE-001.md` — react-virtuoso has built-in scroll restoration
