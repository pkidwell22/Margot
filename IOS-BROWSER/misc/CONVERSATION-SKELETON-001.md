# Ticket: Loading Skeleton UI for Conversation List

**Status**: Ready for Implementation  
**Priority**: Medium  
**Estimated Time**: 1-1.5 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-DONE-AUDIT-001

---

## Problem

The conversation sidebar currently shows a spinner during initial load and when loading more conversations. Spinners provide no spatial context — the user sees a blank area replaced by content, causing layout shift and poor perceived performance. Skeleton UI (pulsing gray placeholder rows) provides:
- Better perceived performance (content feels like it's "filling in")
- No layout shift (skeletons occupy the same space as real items)
- Visual continuity between loading and loaded states

## Solution

Replace spinner loading states with skeleton placeholder rows that match the shape of real conversation items. Applies to: initial load, Load More, and accordion section expansion (if content is lazy-loaded in the future).

---

## Implementation

### Skeleton Component

**File**: `margot-ui/src/components/ConversationSkeleton.tsx`

```typescript
import React from 'react';

interface ConversationSkeletonProps {
  count?: number;
}

export const ConversationSkeleton: React.FC<ConversationSkeletonProps> = ({ count = 5 }) => (
  <div className="conversation-skeleton-list">
    {Array.from({ length: count }).map((_, i) => (
      <div key={i} className="conversation-skeleton-item">
        <div className="skeleton-line skeleton-title" />
        <div className="skeleton-line skeleton-preview" />
        <div className="skeleton-line skeleton-meta" />
      </div>
    ))}
  </div>
);
```

CSS:
```css
.conversation-skeleton-item {
  padding: 12px 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.04);
}

.skeleton-line {
  height: 12px;
  border-radius: 6px;
  background: linear-gradient(
    90deg,
    rgba(255, 255, 255, 0.06) 25%,
    rgba(255, 255, 255, 0.10) 50%,
    rgba(255, 255, 255, 0.06) 75%
  );
  background-size: 200% 100%;
  animation: skeleton-shimmer 1.5s ease-in-out infinite;
}

.skeleton-title {
  width: 70%;
  margin-bottom: 8px;
}

.skeleton-preview {
  width: 90%;
  height: 10px;
  margin-bottom: 6px;
}

.skeleton-meta {
  width: 40%;
  height: 10px;
}

@keyframes skeleton-shimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}
```

### Usage Points

**Initial load** (ConversationList.tsx):
```typescript
if (loading && conversations.length === 0) {
  return <ConversationSkeleton count={8} />;
}
```

**Load More** (bottom of list):
```typescript
{isLoadingMore && <ConversationSkeleton count={3} />}
```

### iOS

Use SwiftUI's `.redacted(reason: .placeholder)` modifier on conversation row views during loading states. This gives the native skeleton effect with zero custom code.

### Cross-Cutting Guardrails

- Run done-audit first so already-shipped skeleton behavior is not reimplemented
- Validate skeleton states with pagination and accordion list paths in the integration matrix

---

## Testing Checklist

- [ ] Initial load shows skeletons instead of spinner
- [ ] Skeletons match dimensions of real conversation items (no layout shift)
- [ ] Shimmer animation runs smoothly
- [ ] Load More shows 3 skeleton rows at bottom
- [ ] Skeletons disappear cleanly when content loads (no flash)
- [ ] iOS uses native `.redacted()` placeholder

## Success Criteria

- [ ] Zero layout shift between skeleton and loaded states
- [ ] Perceived load time feels faster than spinner
- [ ] Works on both desktop and iOS

---

## Related Tickets

- `CONVERSATION-PAGINATION-001.md` — Load More loading state
- `CONVERSATION-PREVIEW-001.md` — Skeleton should include preview line placeholder
- `CONVERSATION-DONE-AUDIT-001.md`
- `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
