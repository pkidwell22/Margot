# BROWSER-001: Architecture and Core Types

## Overview
Define the canonical architecture and core data types for Browser Agent v2. This ticket establishes the state model, plan/step schema, action/result types, and failure taxonomy used by planner, executor, and verifier.

## Priority
P0 - Critical

## Effort
2-3 hours

## Dependencies
None

---

## Requirements
1. Create a short architecture spec describing the planner/executor/verifier flow and data ownership.
2. Define core types:
   - `BrowserState` (url, tab list, snapshot hash, modal state, form fields)
   - `TaskPlan` (goal, steps, success criteria)
   - `PlanStep` (action, params, expected state, retries, required)
   - `ActionResult` (success, observed change, error, telemetry)
   - `FailureReason` enum (login_required, blocked_modal, element_not_found, no_state_change, rate_limited, unknown)
   - `Selector` type with canonical targeting rules:
     - `ref` (preferred when available)
     - `role` + `name` (fallback)
     - `css` (last resort)
3. Define a minimal filesystem layout for v2 code in this repo so later tickets have a target.

## Proposed File Structure
```
margot-backend/app/services/browser_v2/
├── core/
│   ├── types.py
│   ├── state.py
│   ├── plan.py
│   └── failures.py
├── planner/
├── executor/
├── verifier/
├── tools/
├── skills/
└── telemetry/
```

## Implementation Notes
1. Keep types serializable to JSON for storage and replay.
2. Use explicit success criteria per step rather than global “done” signals.
3. Ensure a single source of truth for loop budgets (global step budget + per-step retries).
4. Selector schema is the contract between planner and executor. Invalid selector combinations should be rejected early.

## Success Criteria
1. Core types are documented and agreed upon.
2. The file structure is in place and used by subsequent tickets.
