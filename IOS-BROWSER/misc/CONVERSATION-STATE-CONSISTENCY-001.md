# Ticket: Conversation State Consistency (Desktop + iOS)

**Status**: Partial (foundation implemented)  
**Priority**: Medium  
**Estimated Time**: 2-3 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-API-CONTRACT-001

---

## Problem

Conversation state now spans server and two clients (desktop and iOS). Without explicit consistency rules, users can see stale or conflicting behavior after pinning, reordering, deleting, searching, or paginating across devices.

## Solution

Define source-of-truth and reconciliation rules for conversation state, including what is server-authoritative vs local UI state.

---

## State Ownership Rules

### Server-authoritative

- Conversation order and sort keys
- Pin state and `pin_order`
- Pagination cursors and `has_more`
- Preview text

### Client-local (persisted locally)

- Accordion expanded/collapsed state
- Sidebar scroll position
- Select-mode transient UI state

### Reconciliation

- After server mutations (pin/unpin/reorder/delete), clients refresh affected list slices.
- Optimistic updates must rollback on failure.
- On app foreground/resume, clients run a lightweight list refresh to avoid stale ordering.

### Foundation implementation status (2026-02-09)

- Desktop now invalidates list cache after pin/title mutations and keeps optimistic rollback behavior:
  - `margot-ui/src/store/conversationStore.ts:168`
  - `margot-ui/src/store/conversationStore.ts:200`
- Desktop sidebar scroll position is preserved across rerenders:
  - `margot-ui/src/components/Sidebar.tsx:34`
- iOS list refreshes when app returns to foreground:
  - `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:29`
- iOS pagination append now deduplicates IDs to prevent duplicate rows:
  - `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:91`
- iOS now prefers cursor pagination and falls back to offset when cursor tokens are unavailable:
  - `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:10`

### Slice G consistency updates (2026-02-10)

- Desktop now paginates with cursor-first load-more and deterministic offset fallback:
  - `margot-ui/src/store/conversationStore.ts:205`
- Desktop retries load-more using offset if cursor requests are rejected (HTTP 400):
  - `margot-ui/src/store/conversationStore.ts:242`
- Desktop append path now deduplicates conversation IDs before merging pages:
  - `margot-ui/src/store/conversationStore.ts:33`

### Slice H consistency updates (2026-02-10)

- Desktop accordion expand/collapse state is now persisted in localStorage and restored on app load:
  - `margot-ui/src/store/conversationStore.ts:452`
- Desktop list now renders deterministic month-grouped accordion sections (pinned first, last 7 days section first) with persisted expand/collapse state:
  - `margot-ui/src/utils/monthGrouping.ts:62`
  - `margot-ui/src/components/ConversationList.tsx:128`
- Search mode intentionally bypasses accordion grouping and uses flat list rendering to avoid stale toggle interactions:
  - `margot-ui/src/components/ConversationList.tsx:471`

### Slice I consistency updates (2026-02-10)

- Desktop accordion list now uses virtualized rendering (`react-virtuoso`) while preserving sidebar-owned scroll state via shared scroll parent wiring:
  - `margot-ui/src/components/ConversationList.tsx:2`
  - `margot-ui/src/components/ConversationList.tsx:491`
  - `margot-ui/src/components/Sidebar.tsx:52`
  - `margot-ui/src/App.tsx:541`
- Keyboard traversal is now deterministic across headers and rows (Arrow Up/Down, Home/End, Enter, Left/Right for accordion collapse/expand) via roving-focus state:
  - `margot-ui/src/hooks/useRovingFocus.ts:3`
  - `margot-ui/src/components/ConversationList.tsx:354`
  - `margot-ui/src/components/ConversationItem.tsx:34`
- Global search focus is now wired through sidebar/header state so `Cmd+K` and `/` open and focus conversation search without changing `Cmd+B` sidebar toggle behavior:
  - `margot-ui/src/utils/keyboardShortcuts.ts:29`
  - `margot-ui/src/App.tsx:434`
  - `margot-ui/src/components/ChatLibraryHeader.tsx:24`
- Escape search-clear behavior now explicitly returns focus to the conversation list roving-focus entry, preserving keyboard-only navigation continuity after exiting search:
  - `margot-ui/src/App.tsx:443`
  - `margot-ui/src/components/ConversationList.tsx:37`
- Virtualized fast-scroll mode now uses scroll-seek placeholders and viewport prefill to avoid transient blank rows under high scroll velocity:
  - `margot-ui/src/components/ConversationList.tsx:562`
  - `margot-ui/src/index.css:2792`

### Post-Slice I contract hotfix (2026-02-10)

- Conversation list schema now accepts all persisted conversation types used by active routes (`main`, `coding`, `image`, `video`, `research`, `deep_research_v2`), preventing cursor-page response validation failures (`HTTP 400`) when non-foundation types appear in older pages:
  - `margot-backend/app/models/conversation.py:10`
  - `margot-backend/tests/test_conversation_service.py:62`
  - `margot-ui/src/types.ts:63`
  - `margot-ui/src/hooks/useChat.ts:296`

### Slice J consistency updates (2026-02-10)

- Backend now persists explicit pinned ordering through a dedicated reorder endpoint, with deterministic sequential `pin_order` writes and validation for unknown/unpinned IDs:
  - `margot-backend/app/routers/conversations.py:54`
  - `margot-backend/app/services/conversation_service.py:395`
  - `margot-backend/tests/test_conversation_service.py:186`
- Desktop pinned section now supports drag-handle reorder with optimistic local updates and rollback on API failure; server-authoritative order is re-applied from endpoint response:
  - `margot-ui/src/components/ConversationList.tsx:602`
  - `margot-ui/src/components/ConversationItem.tsx:83`
  - `margot-ui/src/store/conversationStore.ts:369`
- iOS pinned section now supports native reorder (`.onMove`) and immediately refreshes from server after reorder mutation:
  - `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift:103`
  - `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:149`

### Slice K consistency updates (K1 + K2 + K3 + K4 + K5 + K6, 2026-02-10)

- Desktop select-mode state is now centralized in store (`isSelectMode`, selected IDs, last shift-range anchor), ensuring selection survives virtualization rerenders and accordion expand/collapse transitions.
  - `margot-ui/src/store/conversationStore.ts`
  - `margot-ui/src/components/ConversationList.tsx`
- Shift-click range selection is deterministic for the currently rendered list order (search flat mode or expanded accordion rows), avoiding index drift across virtualized rendering.
  - `margot-ui/src/components/ConversationList.tsx`
- Select mode now suppresses pinned drag-handle/menu actions to avoid conflicting mutation pathways while transient selection state is active.
  - `margot-ui/src/components/ConversationItem.tsx`
  - `margot-ui/src/components/ConversationList.tsx`
- Backend bulk delete now enforces server-authoritative safety rules (`max=50`, no duplicates, no unknown IDs, pinned rows rejected), preventing cross-client divergence from partial/unsafe mass mutations.
  - `margot-backend/app/services/conversation_service.py`
  - `margot-backend/app/routers/conversations.py`
- Backend bulk export now returns deterministic zip entry ordering based on requested ID order, ensuring both clients can reconcile exported content predictably.
  - `margot-backend/app/services/conversation_service.py`
  - `margot-backend/tests/test_conversation_service.py`
- Desktop select toolbar now routes bulk export/delete through shared backend endpoints and surfaces backend validation detail in UI toasts, keeping client behavior aligned with server-authoritative rules.
  - `margot-ui/src/App.tsx`
  - `margot-ui/src/services/conversationsApi.ts`
- Desktop bulk delete now requires explicit modal confirmation and blocks pinned selection delete attempts in-UI before request submission.
  - `margot-ui/src/components/BulkDeleteConfirmModal.tsx`
  - `margot-ui/src/App.tsx`
- iOS client now mirrors backend bulk contract at API + view-model layers (`bulkDeleteConversations`, `bulkExportConversations`) and surfaces those mutations in sidebar bulk UI.
  - `IOS-BROWSER/Margot/Margot/Services/APIClient.swift`
  - `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift`
- iOS sidebar now supports selection mode with row multi-select plus bulk export/delete actions with pinned/max safeguards aligned to backend policy.
  - `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift`
- Desktop accordion headers now support deterministic group-level select/clear operations in select mode, including collapsed groups, without disturbing virtualization or roving focus behavior.
  - `margot-ui/src/components/ConversationList.tsx`
  - `margot-ui/src/store/conversationStore.ts`

### Slice L consistency updates (L1, 2026-02-10)

- Desktop jump-to-date options are derived from already-loaded month buckets (`monthGroups`) with per-month counts, so jump state stays consistent with the currently rendered virtualized data window.
  - `margot-ui/src/components/ConversationList.tsx`
  - `margot-ui/src/utils/monthGrouping.ts`
- Selecting a month now performs deterministic UI reconciliation for that loaded bucket: expand the target accordion month if collapsed, scroll to its group header, and move roving focus to that header so keyboard state and viewport remain aligned.
  - `margot-ui/src/components/ConversationList.tsx`
- Jump control is only rendered in grouped list mode (not search mode), avoiding cross-mode focus/selection drift between flat search results and grouped virtualized navigation.
  - `margot-ui/src/components/ConversationList.tsx`
  - `margot-ui/src/index.css`

### Slice L consistency updates (L2, 2026-02-10)

- Desktop jump-to-date now supports explicit target-month loading (`type=month` + "Load & Jump") and uses deterministic pagination progression through existing load-more flow until the month is found or history ends.
  - `margot-ui/src/components/ConversationList.tsx`
  - `margot-ui/src/store/conversationStore.ts`
- Pending jump state is single-flight guarded (`jumpPaginationInFlightRef`) with attempt caps and end-of-list/error status messaging, preventing uncontrolled pagination loops during virtualized rerenders.
  - `margot-ui/src/components/ConversationList.tsx`
- Jump controls are disabled while pagination-jump is in progress, avoiding overlapping load/mutation pathways and preserving stable viewport + keyboard reconciliation.
  - `margot-ui/src/components/ConversationList.tsx`
  - `margot-ui/src/index.css`

### Slice L consistency updates (L3, 2026-02-10)

- Jump-to-date controls now remain available even when no older month buckets are currently loaded, so users can still target deep history directly through month input when pagination has more data.
  - `margot-ui/src/components/ConversationList.tsx`
- Pending jump flow is now explicitly cancelable and includes strict month-key validation (`YYYY-MM`), reducing stuck-jump and invalid-input divergence in long-running virtualized sessions.
  - `margot-ui/src/components/ConversationList.tsx`
  - `margot-ui/src/index.css`
- Pagination jump loop now detects repeated no-growth responses and exits with a warning after bounded retries, preventing indefinite load cycles when backend `hasMore` responses fail to advance history windows.
  - `margot-ui/src/components/ConversationList.tsx`

### Slice M closeout snapshot (Automated run, 2026-02-10)

- Automated release-gate validation rerun completed successfully across backend, desktop, and iOS builds with no new consistency regressions detected in implemented slices A-L.
  - `margot-backend/tests/test_conversation_metadata.py`
  - `margot-backend/tests/test_conversation_service.py`
  - `margot-ui/src/components/ConversationList.tsx`
  - `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift`
- Added backend closeout tests for reconciliation edge cases: cross-page bulk delete selection and stale pinned reorder rejection after cross-client pin-state drift.
  - `margot-backend/tests/test_conversation_service.py`
- Paired manual race-condition sweep (simultaneous desktop+iOS reorder/delete interactions) passed across all runbook scenarios (A/B/C), clearing the final Slice M matrix risk gate.
  - `IOS-BROWSER/misc/CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
  - `IOS-BROWSER/misc/CONVERSATION-MATRIX-MANUAL-QA-RUNBOOK-001.md`

### Slice M closeout snapshot (Paired manual QA, 2026-02-10)

- Scenario A passed: bulk selection/export/delete stayed deterministic across pagination and virtualization boundaries.
- Scenario B passed: cross-client pin reorder race converged to server-authoritative ordering with no persistent divergence.
- Scenario C passed: stale desktop selections reconciled safely after iOS-side deletion with no crash or stuck selection state.
  - `IOS-BROWSER/misc/CONVERSATION-MATRIX-MANUAL-QA-RUNBOOK-001.md`
  - `IOS-BROWSER/misc/CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`

### Remaining consistency work

- Explicit operator rollback toggle + runbook for cursor migration

---

## Multi-Client Scenarios

- Desktop reorders pins while iOS is open
- iOS deletes conversations while desktop has select mode active
- Pagination state continues after remote mutations
- Search results reflect latest server ordering and fields

---

## Testing Checklist

- [x] Mutations from one client are reflected in the other after refresh
- [x] Optimistic updates rollback correctly on failures
- [x] Local UI state (accordion/scroll/select-mode) behaves predictably after refresh
- [x] Server-authoritative ordering wins on conflict

## Success Criteria

- [x] No persistent cross-client divergence for list ordering and pin state
- [x] Users get predictable behavior after mutations from either client
- [x] Reconciliation strategy is documented and implemented

---

## Related Tickets

- `CONVERSATION-PIN-REORDER-001.md`
- `CONVERSATION-PAGINATION-001.md`
- `CONVERSATION-CURSOR-PAGINATION-001.md`
- `CONVERSATION-SCROLL-RESTORE-001.md`
- `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
