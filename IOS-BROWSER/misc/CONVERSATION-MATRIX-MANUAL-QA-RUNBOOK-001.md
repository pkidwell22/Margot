# Ticket: Matrix Closeout Manual QA Runbook (Desktop + iOS)

**Status**: Executed (PASS)  
**Priority**: High  
**Estimated Time**: 10 minutes  
**Assignee**: TBD  
**Depends On**: Slice M automated gates (passed)

---

## Goal

Close the final manual matrix gates with one paired desktop+iOS sweep focused on race/reconciliation behavior:

1. Bulk select/delete behavior across paginated + virtualized boundaries.
2. Cross-client reorder/delete race behavior and server-authoritative reconciliation.

## Execution Result (2026-02-10)

- Scenario A (bulk select across pagination + virtualization): PASS
- Scenario B (desktop+iOS reorder race reconciliation): PASS
- Scenario C (cross-client delete with stale desktop selection): PASS
- Notes: no blocking issues observed during paired manual sweep.

---

## Preconditions (1 minute)

- Desktop app running against current backend build.
- iOS app running (simulator is fine) against the same backend.
- Both clients authenticated as the same user.
- Conversation dataset has enough history for pagination (>= 12 conversations, >= 3 pinned recommended).

If needed, create quick seed data by sending short test prompts from either client.

---

## 10-Minute Timed Sweep

### 0:00-1:00 - Preflight

1. Open desktop sidebar and iOS sidebar side-by-side.
2. Confirm both show the same pinned order and recent unpinned list.
3. On desktop, ensure Load More appears (or can appear after scrolling).

Pass condition:
- Baseline list parity is visually consistent across both clients.

---

### 1:00-4:00 - Scenario A: Bulk Select Across Pagination Boundaries

Desktop steps:

1. Enter Select mode.
2. Select 1-2 rows in currently loaded page.
3. Trigger Load More history.
4. Select additional rows from newly loaded page(s).
5. Use group-level Select All / Clear Group once on a month section.
6. Perform Bulk Export on current selection.
7. Clear selection.
8. Re-select across mixed pages again and perform Bulk Delete (confirm modal).

Expected results:

- Selection state remains correct after pagination append and virtualization rerender.
- Bulk Export succeeds and exports only selected IDs.
- Bulk Delete removes exactly selected unpinned rows and clears selection state.
- No duplicate/de-synced row behavior after delete refresh.

---

### 4:00-7:00 - Scenario B: Cross-Client Pin Reorder Race

Steps:

1. On desktop, reorder pinned items (drag or move controls) and wait for success toast.
2. Without manually refreshing iOS first, on iOS perform a different pinned reorder.
3. Return focus to desktop and trigger a lightweight refresh path (e.g., sidebar reopen/new list fetch).
4. Verify both clients converge to one server-authoritative pinned order.

Expected results:

- No permanent divergence between desktop and iOS pinned order.
- One final order wins (server-authoritative) and both clients eventually match.
- No broken pin_order state (gaps/duplicates/ghost pinned rows).

---

### 7:00-9:00 - Scenario C: Cross-Client Delete While Desktop Select Mode Active

Steps:

1. On desktop, enter Select mode and select a few unpinned rows.
2. On iOS, delete one of those same conversations (single-row delete flow).
3. Back on desktop, attempt bulk action (export or delete) with stale selection.
4. Trigger desktop refresh/load cycle.

Expected results:

- Desktop gracefully reconciles stale selected IDs after refresh/mutation.
- No crash, broken toolbar state, or stuck selected count.
- Remaining selection/actions reflect currently existing rows only.

---

### 9:00-10:00 - Signoff + Evidence Capture

Capture outcomes in matrix doc and mark checklist status:

- Scenario A: pass/fail
- Scenario B: pass/fail
- Scenario C: pass/fail
- Any repro notes (only if fail)

If all three pass, matrix manual gate can be marked complete for release signoff.

---

## Evidence Template (paste into matrix notes)

```
Manual paired QA sweep (YYYY-MM-DD):
- Scenario A (bulk select across pagination + virtualization): PASS|FAIL
- Scenario B (desktop+iOS reorder race reconciliation): PASS|FAIL
- Scenario C (cross-client delete with stale desktop selection): PASS|FAIL
- Notes: <empty if pass; concise repro + expected/actual if fail>
```

---

## Exit Criteria

- All three scenarios are PASS.
- `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md` manual gate checklist is updated.
- Slice M can be marked release-ready for conversation-history scope.
