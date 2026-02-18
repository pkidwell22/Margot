# LOBSTER2-005: Browser Trace Capture

Time estimate (aggressive): 5 hours

## Problem statement

Failure runs are hard to replay because key loop snapshots, action history, and verifier outcomes are not persisted in a single replayable artifact for Ralph flows.

## Scope

- Capture minimal replayable traces for failed browser workflows.
- Redact PII-sensitive fields before persistence.
- Persist final taxonomy code and blocker checkpoint alongside step trace.

## Non-goals

- No candidate skill generation yet (ticket 006).
- No automated promotion logic (ticket 007).
- No new user-facing browser UX.

## Dependencies

- Upstream: LOBSTER2-004.
- Downstream: LOBSTER2-006, LOBSTER2-007, LOBSTER2-009, LOBSTER2-010.

## Files/modules likely touched (exact paths)

- `margot-backend/app/services/browser_control/ralph_loop.py`
- `margot-backend/app/services/browser_control/orchestrator.py`
- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_v2/telemetry/tracer.py`
- `margot-backend/app/config.py`
- `margot-backend/tests/test_ralph_loop.py`
- `margot-backend/tests/test_browser_planner_v2.py`
- `margot-backend/tests/test_browser_control_hybrid_writeback.py`

## Data/contracts/events affected

- Trace document contract: `run_id`, `runtime`, `task_hash`, `steps[]`, `verification[]`, `failure_code`, `checkpoint`, `created_at`.
- Redaction contract: remove emails, phones, tokenized query params, and raw auth IDs.
- Event: `browser.trace.persisted` with `run_id`, `failure_code`, `trace_path`.

## Acceptance criteria (pass/fail)

- Pass: failed run writes one trace artifact with all required keys.
- Pass: trace can be loaded in shadow replay mode without missing required fields.
- Pass: redaction removes direct PII patterns from persisted payload.
- Fail: failed run returns without trace id/path when tracing is enabled.
