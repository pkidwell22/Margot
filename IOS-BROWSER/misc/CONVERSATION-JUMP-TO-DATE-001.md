# Ticket: Jump-to-Date Quick Navigation

**Status**: Implemented (Desktop, Slice L1 + L2 + L3)  
**Priority**: Low  
**Estimated Time**: 2-3 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-ACCORDION-001, CONVERSATION-PAGINATION-MIGRATION-001

---

## Problem

Users with months of conversation history have no way to quickly navigate to a specific time period. They must manually expand accordion sections and scroll, or rely on search (which requires remembering keywords).

## Solution

Add a small month picker dropdown or scrollable month strip above the conversation list. Selecting a month auto-expands that accordion section and scrolls it into view.

## Implementation Notes

- **Trigger**: Small calendar icon or "Jump to..." button at top of sidebar
- **UI**: Dropdown listing all months that have conversations (with counts)
- **Behavior**: On select → expand target accordion section → `scrollIntoView()` the section header
- **Data source**: Derived from `monthGroups` in `groupConversationsByTime()` — no API call needed
- **Visual**: Month names with conversation counts, e.g., "November 2025 (8)"

Example dropdown:
```
Jump to...
├── December 2025 (12)
├── November 2025 (8)
├── October 2025 (15)
├── September 2025 (6)
└── [Load older months...]
```

If the target month hasn't been loaded yet (beyond current pagination), trigger `loadMoreConversations` until the target month appears.

### Implementation Snapshot (2026-02-10)

- L1: Added loaded-month jump dropdown with month counts, accordion expand, and virtualized header scroll/focus.
- L2: Added explicit month target (`type=month`) + pagination-aware "Load & Jump" that continues loading until month found or list end.
- L3: Hardened flow with input validation, cancelable pending jump, controls for empty loaded-month state, and no-progress stall guards to prevent jump loops.
- Desktop validation: `margot-ui` `npm run build` passed.

### Cross-Cutting Guardrails

- Jump behavior must remain compatible with both pagination modes during migration (`CONVERSATION-PAGINATION-MIGRATION-001.md`)
- Add cross-feature coverage with accordion + virtual scrolling + pagination (`CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`)

---

## Testing Checklist

- [x] Month picker shows all loaded months with correct counts
- [x] Selecting a month expands the accordion section
- [x] View scrolls to the selected month's section header
- [x] Works with virtual scrolling (uses `scrollToIndex` API)
- [x] "Load older months" triggers pagination until target month available

## Related Tickets

- `CONVERSATION-ACCORDION-001.md` — Accordion sections are the navigation targets
- `CONVERSATION-VIRTUAL-SCROLL-001.md` — Virtual scrolling needs `scrollToIndex` integration
- `CONVERSATION-PAGINATION-001.md`
- `CONVERSATION-PAGINATION-MIGRATION-001.md`
- `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
