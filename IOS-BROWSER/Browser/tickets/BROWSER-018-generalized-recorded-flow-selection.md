# BROWSER-018: Generalized Recorded Flow Selection

## Overview
Generalize recorded flow loading/selection so deterministic flows can run for non-LinkedIn tasks (e.g., Google Sheets). Allow flows to execute on page-level anchors, not just modal states.

## Priority
P1 - High

## Effort
3-4 hours

## Dependencies
- None

---

## Requirements
1. Load recorded flows from any skill file that contains a "Deterministic Flows (Recorded)" section.
2. Select a flow by matching anchors against the current page content.
3. Support page-level flows (no modal required).
4. Preserve LinkedIn behavior (modal-only) without regression.
5. Update `recorded_flows.py` to be domain-agnostic (remove LinkedIn-specific assumptions in docs/default behavior).
6. Define deterministic flow selection semantics for multiple candidate flows in one skill.

## Implementation Plan
1. Update flow schema to include optional `scope`:
   - `"scope": "modal"` (default if omitted)
   - `"scope": "page"`
2. Update `RalphLoop._should_run_recorded_flow` gating logic explicitly:
   - `scope = recorded_flow.get("scope", "modal")`
   - if `scope == "modal" and not modal_open`: do not run
   - if `scope == "page"`: allow anchor-based run even when no modal is open
3. Update BrowserAgent flow loading logic:
   - Parse all flows from active skill (not hardcoded LinkedIn/easy_apply).
   - Choose flow candidate by anchor match and priority rules.
   - Log selection reason (flow name, scope, matched anchors).
4. Update `recorded_flows.py` naming/docs/defaults to support non-LinkedIn skills cleanly.
5. Define multi-flow disambiguation policy:
   - Highest anchor-match score wins.
   - Tie-break by explicit `priority` (if present), then declaration order.
   - If no flow matches, disable deterministic flow and continue LLM fallback.

## Testing
1. Run LinkedIn Easy Apply and confirm modal-only flow still triggers.
2. Run Google Sheets and confirm page-scoped flows can execute.
3. Confirm LLM fallback occurs when anchors do not match.
4. Verify backward compatibility when `scope` is omitted (defaults to modal).

## Success Criteria
1. Recorded flows work across multiple domains (LinkedIn + Google Sheets).
2. Modal gating remains intact for LinkedIn.
3. Page-scoped flows execute without requiring a modal.
