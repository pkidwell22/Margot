# Ticket: Conversation Backlog Done-Audit and De-Duping

**Status**: In Progress  
**Priority**: Medium  
**Estimated Time**: 1-2 hours  
**Assignee**: TBD  
**Depends On**: None

---

## Problem

Some conversation backlog items may already be partially or fully shipped, but ticket status does not always reflect current code. This causes duplicate implementation and wasted cycles.

## Solution

Add a standing done-audit process and status ledger for conversation tickets so implementation work always starts from verified reality.

---

## Required Process

1. For each conversation ticket, verify implementation directly in code and tests.
2. Assign one status label:
   - `not_started`
   - `partial`
   - `shipped`
   - `superseded`
3. Add evidence paths (file + line references where possible).
4. Mark duplicate tickets as superseded and link replacement ticket(s).
5. Update dependencies so teams do not re-implement shipped pieces.

---

## Deliverable

Maintain a single audit table in this ticket and keep it updated as work lands.

Suggested table columns:
- Ticket
- Audit status
- Evidence
- Gaps remaining
- Last audited date

## Audit Ledger (2026-02-10)

| Ticket | Audit status | Evidence | Gaps remaining | Last audited |
|---|---|---|---|---|
| `CONVERSATION-API-CONTRACT-001.md` | shipped | `margot-backend/app/models/conversation.py:10`, `margot-backend/app/routers/conversations.py:54`, `margot-backend/app/routers/conversations.py`, `margot-backend/app/services/conversation_service.py:395`, `margot-backend/app/services/conversation_service.py`, `margot-ui/src/types.ts:54`, `IOS-BROWSER/Margot/Margot/Models/Conversation.swift:3`, `IOS-BROWSER/Margot/Margot/Services/APIClient.swift`, `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift` | none for current conversation-list contract scope | 2026-02-10 |
| `CONVERSATION-DATABASE-INDEXING-001.md` | shipped | `margot-backend/alembic/versions/009_add_conversation_pin_order_and_indexes.py:28` | production query-plan validation on full dataset | 2026-02-09 |
| `CONVERSATION-PAGINATION-MIGRATION-001.md` | partial | `margot-backend/app/routers/conversations.py:73`, `margot-backend/app/services/conversation_service.py:244`, `margot-ui/src/store/conversationStore.ts:216`, `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:96` | explicit operator-facing rollback toggle UX and migration playbook still pending | 2026-02-10 |
| `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md` | shipped | `IOS-BROWSER/misc/CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`, `IOS-BROWSER/misc/CONVERSATION-MATRIX-MANUAL-QA-RUNBOOK-001.md`, `margot-backend/tests/test_conversation_service.py` | none for current release scope | 2026-02-10 |
| `CONVERSATION-STATE-CONSISTENCY-001.md` | partial | `margot-ui/src/store/conversationStore.ts:150`, `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:29`, `IOS-BROWSER/misc/CONVERSATION-INTEGRATION-TEST-MATRIX-001.md` | explicit operator rollback toggle + migration runbook still pending | 2026-02-10 |
| `CONVERSATION-LIMIT-001.md` | shipped | `margot-ui/src/services/conversationsApi.ts:11`, `margot-ui/src/store/conversationStore.ts:135` | none for foundation scope | 2026-02-09 |
| `CONVERSATION-PAGINATION-001.md` | shipped | `margot-ui/src/store/conversationStore.ts:205`, `margot-ui/src/components/ConversationList.tsx:152`, `margot-ui/src/App.tsx:532` | none for current desktop scope | 2026-02-10 |
| `CONVERSATION-CURSOR-PAGINATION-001.md` | shipped | `margot-backend/app/models/conversation.py:76`, `margot-backend/app/services/conversation_service.py:140`, `margot-ui/src/store/conversationStore.ts:242`, `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:100` | none for current dual-mode implementation scope | 2026-02-10 |
| `CONVERSATION-ACCORDION-001.md` | shipped | `margot-ui/src/components/AccordionSection.tsx:1`, `margot-ui/src/components/ConversationList.tsx:131`, `margot-ui/src/utils/monthGrouping.ts:62`, `margot-ui/src/store/conversationStore.ts:150` | none for current desktop accordion scope | 2026-02-10 |
| `CONVERSATION-PREVIEW-001.md` | shipped | `margot-backend/alembic/versions/010_update_conversation_preview_trigger.py:36`, `margot-ui/src/components/ConversationItem.tsx:59`, `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift:145` | none for foundation scope | 2026-02-09 |
| `CONVERSATION-SCROLL-RESTORE-001.md` | shipped | `margot-ui/src/components/Sidebar.tsx:34` | verify behavior after future virtualization work | 2026-02-09 |
| `CONVERSATION-VIRTUAL-SCROLL-001.md` | shipped | `margot-ui/src/components/ConversationList.tsx:2`, `margot-ui/src/components/ConversationList.tsx:491`, `margot-ui/src/App.tsx:541`, `margot-ui/src/components/Sidebar.tsx:52` | none for current desktop virtualization scope | 2026-02-10 |
| `CONVERSATION-SKELETON-001.md` | shipped | `margot-ui/src/components/ConversationList.tsx:36`, `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift:195` | none for foundation scope | 2026-02-09 |
| `CONVERSATION-KEYBOARD-NAV-001.md` | shipped | `margot-ui/src/hooks/useRovingFocus.ts:3`, `margot-ui/src/components/ConversationList.tsx:354`, `margot-ui/src/components/ConversationItem.tsx:34`, `margot-ui/src/utils/keyboardShortcuts.ts:29` | none for current desktop keyboard navigation scope | 2026-02-10 |
| `CONVERSATION-BULK-OPS-001.md` | shipped | `margot-ui/src/store/conversationStore.ts`, `margot-ui/src/components/ConversationList.tsx`, `margot-ui/src/components/ConversationItem.tsx`, `margot-ui/src/components/ChatLibraryHeader.tsx`, `margot-ui/src/App.tsx`, `margot-ui/src/components/BulkDeleteConfirmModal.tsx`, `margot-ui/src/services/conversationsApi.ts`, `margot-backend/app/models/conversation.py`, `margot-backend/app/routers/conversations.py`, `margot-backend/app/services/conversation_service.py`, `margot-backend/tests/test_conversation_service.py`, `IOS-BROWSER/Margot/Margot/Services/APIClient.swift`, `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift`, `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift` | matrix closeout QA still pending in integration matrix ticket | 2026-02-10 |
| `CONVERSATION-JUMP-TO-DATE-001.md` | shipped | `margot-ui/src/components/ConversationList.tsx`, `margot-ui/src/index.css`, `IOS-BROWSER/misc/CONVERSATION-JUMP-TO-DATE-001.md` | none for Slice L desktop scope (release-wide matrix closeout tracked separately) | 2026-02-10 |
| `CONVERSATION-PIN-REORDER-001.md` | shipped | `margot-backend/app/routers/conversations.py:54`, `margot-backend/app/services/conversation_service.py:395`, `margot-backend/tests/test_conversation_service.py:186`, `margot-ui/src/components/ConversationList.tsx:602`, `margot-ui/src/components/ConversationItem.tsx:83`, `margot-ui/src/store/conversationStore.ts:369`, `IOS-BROWSER/Margot/Margot/Views/ConversationSidebar.swift:103`, `IOS-BROWSER/Margot/Margot/ViewModels/ConversationListViewModel.swift:149` | none for Slice J scope | 2026-02-10 |

### Notes

- Foundation slices A-M are implemented and validated for scoped desktop/iOS/backend checkpoints (`backend tests`, `desktop build`, `iOS build` where applicable).
- Slice M automated closeout gates passed (`39` backend tests, desktop build pass, iOS build success) and paired manual QA sweep (A/B/C) passed.
- No ticket is currently marked `superseded`; backlog items remain active with updated dependencies.

---

## Testing Checklist

- [x] Every conversation ticket in `IOS-BROWSER/misc` has an audit entry
- [x] Tickets marked `shipped` include concrete code/test evidence
- [ ] Tickets marked `superseded` include pointer to active replacement
- [ ] Sprint planning references this audit before implementation

## Success Criteria

- [ ] No team time spent re-implementing already-shipped conversation features
- [ ] Ticket status reflects actual implementation state
- [ ] Planning meetings can trust backlog accuracy

---

## Related Tickets

- `CONVERSATION-SKELETON-001.md`
- `CONVERSATION-PAGINATION-001.md`
- `CONVERSATION-ACCORDION-001.md`
- `CONVERSATION-PREVIEW-001.md`
