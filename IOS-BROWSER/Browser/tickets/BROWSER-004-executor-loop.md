# BROWSER-004: Executor Loop

## Overview
Implement a deterministic executor that runs one plan step at a time, with retries, loop detection, and explicit step budgets.

## Priority
P0 - Critical

## Effort
3-4 hours

## Dependencies
- BROWSER-001
- BROWSER-002

---

## Requirements
1. Executor runs `TaskPlan` sequentially and uses `BrowserToolAdapter` for actions.
2. Enforce a global step budget and per-step retry budget.
3. Integrate loop detection using multiple signals:
   - action signature history
   - URL changes
   - element refs
   - modal state
   - snapshot hash (as a secondary signal)
4. Provide step-level outcome reporting and stop-on-failure modes.
5. Support pause/resume for gated actions (see BROWSER-008).

## Implementation Notes
1. Always capture `BrowserState` before and after each action.
2. Attach telemetry to every action execution.
3. Support `required=false` steps so the plan can continue on non-critical failures.
4. If repeated failures occur on a step, trigger replan or fallback paths instead of infinite retries.

## Success Criteria
1. Executor can complete a 3-step plan with deterministic results.
2. Executor halts when budget is exhausted and returns a clear failure reason.
