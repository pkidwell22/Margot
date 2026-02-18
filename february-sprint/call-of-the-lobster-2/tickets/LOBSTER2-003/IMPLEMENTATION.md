# LOBSTER2-003 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-003-skill-capability-enforcement`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Add `skills_policy_mode` setting in `app/config.py` with default `monitor`.
2. Update browser tool dispatch to call a shared policy checker before execution.
3. In monitor mode: log and annotate step detail with violation metadata.
4. In enforce mode: return deterministic policy-blocked result (`error=tool_not_allowed`).
5. Surface violations in chat-level tool result handling for auditability.

## Risk and rollback

- Risk: false positives if `allowed_tools` lists are incomplete in existing skills.
- Risk: user-visible interruptions when enforce mode is enabled too early.
- Rollback: switch to `skills_policy_mode=monitor` and keep violation logging active while skill metadata is corrected.
