# BROWSER-007: Model Routing Policy

## Overview
Implement a model routing layer that selects the best model for planner, executor, verifier, and vision fallback roles.

## Priority
P1 - High

## Effort
~2 hours

## Dependencies
- BROWSER-003
- BROWSER-004
- BROWSER-005

---

## Requirements
1. Define roles: `planner`, `executor`, `verifier`, `vision`.
2. Add routing rules based on task complexity and failure history.
3. Allow per-domain overrides (e.g., LinkedIn uses stronger planner).
4. Expose a single config object for all model choices.
5. Define explicit escalation thresholds and budgets:
   - max escalations per step
   - max escalations per run
   - per-run cost cap (soft)

## Implementation Notes
1. Keep routing deterministic and testable.
2. Support escalation when repeated verification failures occur.
3. Always fall back to the baseline model when caps are exceeded.

## Success Criteria
1. Planner and executor use different models by default.
2. Vision model is only used when standard selection fails.
