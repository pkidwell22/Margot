# LOBSTER2-004 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-004-browser-failure-taxonomy`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Add a taxonomy mapper module for Ralph and browser_v2 failure reasons.
2. Normalize `failure_reason` output at orchestrator and tool boundary (`handle_browser_control`).
3. Extend verification layer to flag failure classes for common blockers (captcha, auth, validation).
4. Ensure final result payload includes canonical code, retriable flag, and user-safe guidance.
5. Add telemetry emission at failure finalization.

## Risk and rollback

- Risk: over-broad heuristics misclassify retriable failures as hard blockers.
- Risk: existing callers relying on old free-form text fail if field contracts change abruptly.
- Rollback: preserve old `failure_reason` text field as legacy alias while adding `failure_code` contract.
