# Ticket: Bulk Operations for Conversations

**Status**: Backlog  
**Priority**: Low  
**Estimated Time**: 4-5 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-PAGINATION-001, CONVERSATION-ACCORDION-001

---

## Problem

Users with 100+ conversations have no way to manage them in bulk. Deleting old conversations one-by-one is tedious. Exporting multiple conversations requires repeating the export flow for each.

## Solution

Add a "Select Mode" toggle that enables multi-select checkboxes on conversation items. Supports:
- **Click** individual checkboxes
- **Shift+Click** for range selection
- **Select All in Group** button on accordion headers
- Bulk actions toolbar: Delete Selected, Export Selected

## Implementation Notes

### Frontend
- Add `selectedIds: Set<string>` to conversation store
- Add `isSelectMode: boolean` toggle
- Render checkboxes in ConversationItem when select mode active
- Floating action bar at bottom of sidebar with bulk actions
- Shift+Click range selection: track `lastSelectedIndex` and select range

### Backend
- Add `DELETE /api/conversations/bulk` endpoint accepting `{ ids: string[] }`
- Add `POST /api/conversations/bulk-export` endpoint (returns zip of exported conversations)
- Both require confirmation — frontend must prompt before executing

### Safety
- Bulk delete requires confirmation dialog with count: "Delete 15 conversations? This cannot be undone."
- Maximum selection: 50 at a time (prevent accidental mass deletion)
- Cannot bulk-delete pinned conversations (must unpin first)

---

## Testing Checklist

- [ ] Select mode toggle shows/hides checkboxes
- [ ] Individual selection works
- [ ] Shift+Click range selection works
- [ ] Select All in Group selects all items in an accordion section
- [ ] Bulk delete with confirmation
- [ ] Bulk export generates downloadable zip
- [ ] Cannot delete pinned conversations in bulk
- [ ] Deselect all on exit select mode
- [ ] Works with virtual scrolling

## Related Tickets

- `CONVERSATION-ACCORDION-001.md` — "Select All in Group" operates on accordion sections
