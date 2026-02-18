# LOBSTER2-005 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-005-browser-trace-capture`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Extend Ralph result finalization to include trace summary fields and taxonomy code.
2. Reuse `browser_v2/telemetry/tracer.py` redaction logic for Ralph traces to avoid duplicate PII scrub code.
3. Add trace persistence helper for browser_control runs with deterministic filename and retention cleanup.
4. Attach `trace_id` and `trace_path` to tool result payload for downstream recovery flow.
5. Add config toggles for trace output directory and retention days.

## Risk and rollback

- Risk: excessive snapshot payload size increases disk usage and latency.
- Risk: accidental persistence of unredacted user data in trace fields.
- Rollback: disable trace persistence by flag and fall back to in-memory failure summary only.
