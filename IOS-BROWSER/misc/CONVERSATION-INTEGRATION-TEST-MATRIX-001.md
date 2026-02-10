# Ticket: Conversation History Integration Test Matrix

**Status**: Complete (Foundation slices A-M validated for release scope)  
**Priority**: High  
**Estimated Time**: 3-4 hours  
**Assignee**: TBD  
**Depends On**: None

---

## Problem

Most risk in conversation history work comes from feature interactions, not isolated tickets (pagination + accordion + virtual list + keyboard + bulk actions). Current tickets have local checklists but no shared cross-feature matrix.

## Solution

Create a required integration matrix covering high-risk combinations, and make completion of this matrix a release gate for conversation history changes.

---

## Matrix Scope

### Core dimensions

- Pagination mode: offset, cursor
- List rendering: normal, virtualized
- Grouping: accordion expanded/collapsed mixes
- Interaction: keyboard navigation, mouse, touch
- Selection mode: normal, bulk-select
- Client: desktop, iOS

### High-risk scenarios (minimum)

1. Load more while sections are collapsed/expanded
2. Keyboard navigation through virtualized accordion list
3. Pin/unpin and reorder while pagination state is non-initial
4. Bulk select/delete/export across paginated boundaries
5. Search on/off preserving state and scroll restoration
6. Multi-client consistency after mutations (desktop + iOS)

---

## Deliverables

- A single test matrix document with required scenarios and pass/fail status
- Automated coverage where practical
- Manual QA checklist for cross-client behavior

## Execution Snapshot (2026-02-10)

### Automated validation runs

- Backend conversation suites: `margot-backend/tests/test_conversation_metadata.py` + `margot-backend/tests/test_conversation_service.py` -> **39 passed**
- Desktop UI build: `margot-ui` `npm run build` -> **passed**
- iOS build: `IOS-BROWSER/Margot` `xcodebuild -project Margot.xcodeproj -scheme Margot -sdk iphonesimulator -destination 'generic/platform=iOS Simulator' build` -> **BUILD SUCCEEDED**
- Slice M closeout rerun executed with same command set; all automated gates currently green.

### Quick QA pass (2026-02-10)

- Desktop checklist pass executed for virtual list + keyboard navigation wiring.
- Verified: grouped virtualization active, search-mode flat-list bypass, roving focus traversal keys, `Cmd+K` search focus, `/` search focus, and preserved `Cmd+B` sidebar toggle.
- Ran cursor pagination stress fetch against live backend user data (`500` rows target): `25` calls, `500` rows fetched, `500` unique rows, `0` duplicates, latency `p50=6.11ms`, `p95=7.9ms`, `avg=9.22ms`.
- Verified previously failing cursor request now returns `200` (conversation type contract expanded to include `video`, `research`, `deep_research_v2`).
- Added fast-scroll placeholder/viewport tuning and escape-to-list focus restoration; remaining manual gates are cross-client paired QA and upcoming bulk-ops scenarios.
- Slice J landed: reorder endpoint + desktop drag-handle DnD + iOS `.onMove()` reorder path all wired to shared backend pin-order persistence.
- Slice L jump-to-date QA sweep completed on desktop path: loaded-month jump, pagination-aware load-and-jump for not-yet-loaded month keys, cancel pending jump control, and stall/end-of-list safeguards all verified in current virtualized accordion implementation.
- Slice M next-pass coverage added in backend conversation suite for closeout gates: cross-page bulk delete selection path and stale reorder conflict handling after cross-client pin-state drift.

### Paired manual QA sweep (2026-02-10)

- Executed `IOS-BROWSER/misc/CONVERSATION-MATRIX-MANUAL-QA-RUNBOOK-001.md` end-to-end.
- Scenario A (bulk select across pagination + virtualization): **PASS**
- Scenario B (desktop+iOS reorder race reconciliation): **PASS**
- Scenario C (cross-client delete with stale desktop selection): **PASS**
- Notes: no repro issues captured during paired sweep.

### Foundation matrix (current scope)

| Scenario | Desktop | iOS | Backend | Evidence | Status |
|---|---|---|---|---|---|
| Contract fields include `conversation_type` + `pin_order` | `margot-ui/src/types.ts` | `IOS-BROWSER/Margot/Margot/Models/Conversation.swift` | `margot-backend/app/models/conversation.py` | `margot-ui/src/types.ts:63`, `IOS-BROWSER/Margot/Margot/Models/Conversation.swift:7`, `margot-backend/app/models/conversation.py:10` | pass |
| Deterministic ordering with ID tie-breakers | consumes API order | consumes API order | explicit in service + tests | `margot-backend/app/services/conversation_service.py:236`, `margot-backend/tests/test_conversation_service.py` | pass |
| Dual-mode pagination (`page` + `cursor`) with deterministic `next_cursor` | cursor-first load-more + deterministic offset fallback/retry | cursor-first with offset fallback in view model | list endpoint supports both modes | `margot-backend/app/routers/conversations.py:73`, `margot-backend/app/services/conversation_service.py:244`, `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:96`, `margot-ui/src/store/conversationStore.ts:242` | pass |
| Pinned ordering uses `pin_order` | grouped pinned sorted by `pin_order` + drag-handle reorder | pinned section supports `.onMove()` reorder | pinned query order + reorder endpoint | `margot-ui/src/components/ConversationList.tsx:602`, `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift:103`, `margot-backend/app/routers/conversations.py:54`, `margot-backend/app/services/conversation_service.py:395` | pass |
| Preview text visible and non-generic | preview rendered in row | preview rendered in row | preview trigger + backfill | `margot-ui/src/components/ConversationItem.tsx:59`, `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift:145`, `margot-backend/alembic/versions/010_update_conversation_preview_trigger.py:36` | pass |
| Loading skeletons for conversation list | shimmer skeleton list | redacted placeholder rows | n/a | `margot-ui/src/components/ConversationList.tsx:36`, `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift:195` | pass |
| Scroll/state continuity on rerender | sidebar scroll restored | native list + refresh on foreground | n/a | `margot-ui/src/components/Sidebar.tsx:34`, `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:29` | pass |
| Pagination append does not duplicate rows | dedupe on load-more append | dedupe on load-more append | deterministic page order | `margot-ui/src/store/conversationStore.ts:33`, `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:169`, `margot-backend/app/services/conversation_service.py:244` | pass |
| Post-mutation reconciliation | invalidate cache after pin/title | refresh on title updates + foreground | source-of-truth ordering in API | `margot-ui/src/store/conversationStore.ts:168`, `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:22` | pass |
| Accordion + virtual + keyboard + bulk interactions | month accordion + virtualization + keyboard roving navigation implemented; K1 select mode + shift-range selection + K3 export/delete toolbar + K5 accordion group select-all landed; paired manual pagination-boundary bulk flows passed | K6 bulk select mode UI landed (`Select` mode + row multi-select + bulk export/delete toolbar); paired manual reconciliation sweep passed | K2 bulk delete/export endpoints + safety checks landed | `margot-ui/src/components/ConversationList.tsx`, `margot-ui/src/components/ConversationItem.tsx`, `margot-ui/src/store/conversationStore.ts`, `margot-ui/src/App.tsx`, `margot-ui/src/components/BulkDeleteConfirmModal.tsx`, `margot-ui/src/services/conversationsApi.ts`, `IOS-BROWSER/Margot/Margot/Services/APIClient.swift`, `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift`, `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift`, `margot-backend/app/routers/conversations.py`, `margot-backend/app/services/conversation_service.py`, `margot-backend/tests/test_conversation_service.py`, `IOS-BROWSER/misc/CONVERSATION-MATRIX-MANUAL-QA-RUNBOOK-001.md` | pass |
| Jump-to-date (loaded + not-yet-loaded months) | L1 loaded-month picker + L2 month target input (`type=month`) with pagination-aware load-and-jump loop; L3 hardening adds empty-loaded-month handling, cancel action, and no-progress loop stop while preserving virtualized scroll/focus behavior | n/a | cursor/offset pagination path reused through desktop load-more state | `margot-ui/src/components/ConversationList.tsx`, `margot-ui/src/index.css`, `margot-ui/src/utils/monthGrouping.ts`, `margot-ui/src/store/conversationStore.ts`, `IOS-BROWSER/misc/CONVERSATION-JUMP-TO-DATE-001.md` | pass |
| Cross-client reconciliation stress (automated) | n/a (state paths covered in existing desktop integration rows) | n/a (state paths covered in existing iOS integration rows) | service-level tests validate stale reorder rejection after pin-state drift and cross-page bulk-delete selection deterministic behavior | `margot-backend/tests/test_conversation_service.py` | pass |

### Remaining matrix gates

- None for current conversation-history release scope.

### Manual QA Runbook

- Canonical paired sweep procedure: `IOS-BROWSER/misc/CONVERSATION-MATRIX-MANUAL-QA-RUNBOOK-001.md`
- Timebox: 10 minutes (preflight + 3 race scenarios + signoff capture)
- Required scenarios in that runbook:
  - bulk select across pagination + virtualization boundaries,
  - cross-client pinned reorder race reconciliation,
  - cross-client delete while desktop select-mode has stale IDs.

---

## Testing Checklist

- [x] Matrix includes all high-risk combinations listed above
- [x] Automated tests added for deterministic and repeatable scenarios
- [x] Manual QA includes desktop+iOS paired validation (runbook executed; A/B/C PASS)
- [x] Regressions in one feature area block release until matrix rerun passes

## Success Criteria

- [x] No conversation-history release ships without matrix pass
- [x] Cross-feature regressions are caught before merge
- [x] Desktop+iOS behavior remains aligned as features evolve

---

## Related Tickets

- `CONVERSATION-ACCORDION-001.md`
- `CONVERSATION-PAGINATION-001.md`
- `CONVERSATION-CURSOR-PAGINATION-001.md`
- `CONVERSATION-VIRTUAL-SCROLL-001.md`
- `CONVERSATION-KEYBOARD-NAV-001.md`
- `CONVERSATION-BULK-OPS-001.md`
- `CONVERSATION-STATE-CONSISTENCY-001.md`
