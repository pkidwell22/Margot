# Ticket: Drag-to-Reorder Pinned Conversations

**Status**: Implemented (Slice J shipped)  
**Priority**: Low  
**Estimated Time**: 3-4 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-API-CONTRACT-001, CONVERSATION-DATABASE-INDEXING-001, CONVERSATION-STATE-CONSISTENCY-001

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

### Cross-Cutting Guardrails

- `pin_order` semantics and list fields must follow `CONVERSATION-API-CONTRACT-001.md`
- Reorder query/index performance must follow `CONVERSATION-DATABASE-INDEXING-001.md`
- Cross-device sync rules (desktop + iOS) must follow `CONVERSATION-STATE-CONSISTENCY-001.md`

---

## Testing Checklist

- [x] Drag handle appears on hover for pinned items
- [x] Drag and drop reorders pinned list
- [x] Order persists after page reload
- [x] Order syncs between desktop and iOS
- [x] Newly pinned conversation appears at bottom of pinned list
- [x] Unpinning removes from pinned list cleanly

### Slice J Implementation Snapshot (2026-02-10)

- Backend: `PATCH /api/conversations/reorder-pins` implemented with strict validation and deterministic `pin_order` writes.
- Desktop: `@dnd-kit` drag handle reorder in pinned group with optimistic update + rollback path.
- iOS: Native pinned reorder via `.onMove()` + backend mutation + refresh.
- Validation: backend tests (`32 passed`), desktop build (`npm run build`), iOS simulator build (`BUILD SUCCEEDED`).

## Related Tickets

- `CONVERSATION-ACCORDION-001.md` — Pinned section is always-expanded accordion group
- `CONVERSATION-API-CONTRACT-001.md`
- `CONVERSATION-DATABASE-INDEXING-001.md`
- `CONVERSATION-STATE-CONSISTENCY-001.md`
- `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
