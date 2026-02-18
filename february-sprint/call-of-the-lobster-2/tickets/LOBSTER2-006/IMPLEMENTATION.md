# LOBSTER2-006 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-006-candidate-skill-builder-from-trace`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Add trace-to-prompt transformer that extracts blocker checkpoint and likely selector drift.
2. Extend `SkillGenerator` with `create_candidate_from_trace(trace_id)` entrypoint.
3. Persist candidate artifacts under `.candidates` namespace with explicit quarantine state.
4. Enrich `skill_meta.json` with trace provenance fields.
5. Emit candidate generation event and summary for recovery pipeline consumption.

## Risk and rollback

- Risk: low-quality candidate prompts create noisy invalid code outputs.
- Risk: candidate path collides with live generated skills naming.
- Rollback: keep candidate generation flag off and retain manual trace review workflow.
