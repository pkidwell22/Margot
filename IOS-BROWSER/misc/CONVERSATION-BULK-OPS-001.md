# Ticket: Bulk Operations for Conversations

**Status**: Implemented (K1-K6 landed; matrix closeout QA pending)  
**Priority**: Low  
**Estimated Time**: 4-5 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-PAGINATION-001, CONVERSATION-ACCORDION-001, CONVERSATION-API-CONTRACT-001, CONVERSATION-STATE-CONSISTENCY-001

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

### K1 Implementation Snapshot (2026-02-10)

- Desktop select-mode foundation is now wired end-to-end.
- Added select-mode + multi-select state in store, including shift-range anchor tracking and explicit clear/reset behavior.
- Added `Select Mode` toggle in chat-library menu.
- Added select-mode row checkboxes in conversation list/items with shift-click range selection.
- Added sidebar selection toolbar with selected-count + `Clear All` + `Done` actions.
- Disabled pinned drag/menu actions while select mode is active to keep keyboard + virtualization interaction stable.

K1 files:
- `margot-ui/src/store/conversationStore.ts`
- `margot-ui/src/components/ConversationList.tsx`
- `margot-ui/src/components/ConversationItem.tsx`
- `margot-ui/src/components/ChatLibraryHeader.tsx`
- `margot-ui/src/App.tsx`
- `margot-ui/src/index.css`

### Backend
- Add `DELETE /api/conversations/bulk` endpoint accepting `{ ids: string[] }`
- Add `POST /api/conversations/bulk-export` endpoint (returns zip of exported conversations)
- Both require confirmation — frontend must prompt before executing

### K2 Implementation Snapshot (2026-02-10)

- Added backend bulk delete endpoint + service flow:
  - `DELETE /api/conversations/bulk`
- Added backend bulk export endpoint + deterministic zip archive generation:
  - `POST /api/conversations/bulk-export`
- Added backend safety and determinism guards:
  - rejects empty IDs
  - rejects duplicate IDs
  - max selection `50`
  - rejects unknown IDs
  - rejects pinned IDs for bulk delete
  - deterministic export file ordering by requested ID order
- Added backend regression coverage for bulk delete + bulk export behavior.

K2 files:
- `margot-backend/app/models/conversation.py`
- `margot-backend/app/routers/conversations.py`
- `margot-backend/app/services/conversation_service.py`
- `margot-backend/tests/test_conversation_service.py`

### K3 Implementation Snapshot (2026-02-10)

- Added desktop API wiring for bulk endpoints:
  - `bulkDeleteConversations(...)`
  - `bulkExportConversations(...)`
- Added select-toolbar bulk actions in sidebar:
  - `Export Selected`
  - `Delete Selected`
- Added desktop bulk delete confirmation modal for multi-delete flow.
- Added desktop guardrails:
  - blocks/disabled bulk delete when selected set includes pinned conversations
  - max selection warning for >50 selected conversations
  - backend detail errors surfaced in toast feedback

K3 files:
- `margot-ui/src/services/conversationsApi.ts`
- `margot-ui/src/App.tsx`
- `margot-ui/src/components/BulkDeleteConfirmModal.tsx`
- `margot-ui/src/index.css`

### K4 Implementation Snapshot (2026-02-10)

- Added iOS APIClient bulk endpoint support:
  - `bulkDeleteConversations(userId:ids:)`
  - `bulkExportConversations(userId:ids:format:)`
- Added iOS ViewModel bulk operation methods:
  - `bulkDeleteConversations(ids:)`
  - `bulkExportConversations(ids:format:)`
- Staged iOS UX delivery explicitly:
  - list-level edit/multi-select UI remains deferred while backend + desktop parity ships first
  - bulk operation APIs are now available for next iOS UI slice

K4 files:
- `IOS-BROWSER/Margot/Margot/Services/APIClient.swift`
- `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift`

### K5 Implementation Snapshot (2026-02-10)

- Added desktop "Select All" / "Clear Group" controls at accordion headers during select mode.
- Group-level selection now works across pinned, last-7-days, and month buckets, including collapsed month groups.
- Group toggles route through centralized selection store state for deterministic select/clear behavior.

K5 files:
- `margot-ui/src/components/ConversationList.tsx`
- `margot-ui/src/store/conversationStore.ts`
- `margot-ui/src/App.tsx`
- `margot-ui/src/index.css`

### K6 Implementation Snapshot (2026-02-10)

- Added iOS bulk list selection UI flow in sidebar:
  - `Select` mode toggle in header
  - row-level multi-select checkmarks
  - bulk action toolbar (`Export`, `Delete`, `Clear`)
  - delete confirmation dialog
  - selection safety warnings for pinned and >50 constraints
- Wired iOS bulk export to native file export flow.
- Wired iOS bulk delete to refresh list and clear active conversation if deleted.

K6 files:
- `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift`
- `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift`

### Safety
- Bulk delete requires confirmation dialog with count: "Delete 15 conversations? This cannot be undone."
- Maximum selection: 50 at a time (prevent accidental mass deletion)
- Cannot bulk-delete pinned conversations (must unpin first)

### Cross-Cutting Guardrails

- Ensure bulk endpoints return consistent fields/sorting for post-action refresh (`CONVERSATION-API-CONTRACT-001.md`)
- Ensure multi-client consistency and rollback behavior follows `CONVERSATION-STATE-CONSISTENCY-001.md`
- Validate interaction behavior against the shared cross-feature matrix

---

## Testing Checklist

- [x] Select mode toggle shows/hides checkboxes
- [x] Individual selection works
- [x] Shift+Click range selection works
- [x] Select All in Group selects all items in an accordion section
- [x] Bulk delete with confirmation
- [x] Bulk export generates downloadable zip
- [x] Cannot delete pinned conversations in bulk
- [x] Deselect all on exit select mode
- [x] Works with virtual scrolling
- [x] Backend bulk delete endpoint enforces duplicate/max/pinned safety rules
- [x] Backend bulk export endpoint returns deterministic zip archive
- [x] iOS bulk list selection UI and bulk actions are implemented

## Related Tickets

- `CONVERSATION-ACCORDION-001.md` — "Select All in Group" operates on accordion sections
- `CONVERSATION-API-CONTRACT-001.md`
- `CONVERSATION-STATE-CONSISTENCY-001.md`
- `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
