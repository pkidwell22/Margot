# Ticket: Drag-to-Reorder Pinned Conversations

**Status**: Backlog  
**Priority**: Low  
**Estimated Time**: 3-4 hours  
**Assignee**: TBD  
**Depends On**: None

---

## Problem

Pinned conversations render in creation/pin order with no user control. Users with 5+ pinned conversations want to prioritize which appear first (e.g., most-used reference docs at top).

## Solution

Add drag-and-drop reordering within the Pinned section using a lightweight library like `@dnd-kit/core` (already commonly used in React projects). Persist order via a `pin_order` integer field on the backend.

## Implementation Notes

### Backend
- Add `pin_order: int` column to conversations table (nullable, default null)
- When pinning: assign `pin_order = max(pin_order) + 1` for that user
- Add `PATCH /api/conversations/reorder-pins` endpoint: `{ ordered_ids: string[] }`
- Endpoint sets `pin_order` = index position for each conversation

### Frontend
- Install `@dnd-kit/core` and `@dnd-kit/sortable`
- Wrap pinned conversations in `SortableContext`
- Each pinned item gets a drag handle (grip icon, visible on hover)
- On drag end: call reorder endpoint, optimistically update local state
- Drag handle only appears in pinned section (not in month groups)

### iOS
- SwiftUI `List` supports `.onMove()` modifier natively
- Requires `EditButton()` or a custom drag handle

---

## Testing Checklist

- [ ] Drag handle appears on hover for pinned items
- [ ] Drag and drop reorders pinned list
- [ ] Order persists after page reload
- [ ] Order syncs between desktop and iOS
- [ ] Newly pinned conversation appears at bottom of pinned list
- [ ] Unpinning removes from pinned list cleanly

## Related Tickets

- `CONVERSATION-ACCORDION-001.md` — Pinned section is always-expanded accordion group
