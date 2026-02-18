# LOBSTER2-009 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-009-recovery-orchestrator-loop`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Add recovery orchestrator service to coordinate classifier, trace loader, candidate builder, and validator.
2. Integrate recovery hook in browser agent failure exit path.
3. Add configurable retry budget (`max_recovery_attempts`) and stop reasons.
4. Persist per-attempt records with candidate and replay outcomes.
5. Expose concise recovery outcome in chat/browser tool response payload.

## Risk and rollback

- Risk: nested retries significantly increase latency for already failing tasks.
- Risk: repeated candidate generation for non-recoverable failures creates noise.
- Rollback: disable automatic recovery path; keep manual trace and candidate tooling available.
