# LOBSTER2-007 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-007-candidate-validation--shadow-replay`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Add candidate validation service that chains static validation + generated tests.
2. Implement shadow replay executor using source trace task context.
3. Compute improvement delta (`success_change`, `retry_change`, `blocker_change`) and make promote/reject decision.
4. Persist decision records in candidate metadata and registry index.
5. Add guarded promotion path that updates live generated skills only when flag is on.

## Risk and rollback

- Risk: flaky shadow replays lead to false rejections/promotions.
- Risk: replay environment differs from failure environment and biases decisions.
- Rollback: keep all candidates quarantined (disable promotion path) and retain decision artifacts for manual review.
