# LOBSTER2-008 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-008-upwork-adapter-v1`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Add `upwork_adapter.py` with deterministic state machine and selector maps.
2. Route Upwork tasks in `BrowserAgent._create_execution_plan` to adapter checkpoints.
3. Add adapter-aware verification for submit CTA, required fields, and blocker states.
4. Map adapter failures to canonical taxonomy from ticket 004.
5. Emit per-checkpoint progress events and summary payload.

## Risk and rollback

- Risk: selector drift across Upwork experiments reduces checkpoint reliability.
- Risk: anti-bot/captcha detection can produce unstable retries.
- Rollback: keep `ENABLE_UPWORK_ADAPTER` off and fall back to generic browser loop while retaining adapter code behind flag.
