# BROWSER-018: Generalized Recorded Flow Selection

## Overview
Generalize recorded flow loading/selection so deterministic flows can run for non-LinkedIn tasks (e.g., Google Sheets). Allow flows to execute on page-level anchors, not just modal states.

## Priority
P1 - High

## Effort
2-3 hours

## Dependencies
- BROWSER-017

---

## Requirements
1. Load recorded flows from any skill file that contains a "Deterministic Flows (Recorded)" section.
2. Select a flow by matching anchors against the current page content.
3. Support page-level flows (no modal required).
4. Preserve LinkedIn behavior (modal-only) without regression.

## Implementation Plan
1. Update flow schema to include optional `scope`:
   - `"scope": "modal"` (default if omitted)
   - `"scope": "page"`
2. Update the BrowserAgent recorded flow loader to:
   - Parse all flows in the active skill.
   - Choose a flow whose anchors match current page content.
3. Update RalphLoop to:
   - Allow page-scoped flows to run when `modal_open` is false.
   - Keep modal-only gating for LinkedIn flows.
4. Add logging to show which flow was selected and why (anchor match + scope).

## Testing
1. Run LinkedIn Easy Apply and confirm modal-only flow still triggers.
2. Run Google Sheets and confirm page-scoped flows can execute.
3. Confirm LLM fallback occurs when anchors do not match.

## Success Criteria
1. Recorded flows work across multiple domains (LinkedIn + Google Sheets).
2. Modal gating remains intact for LinkedIn.
3. Page-scoped flows execute without requiring a modal.
