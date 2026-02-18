# LOBSTER2-012: Rollout, Telemetry, and Runbook

Time estimate (aggressive): 5 hours

## Problem statement

Even with working features and gates, operations lacks a single rollout and on-call workflow with telemetry dimensions aligned to blocker taxonomy and recovery flow.

## Scope

- Add rollout flags and staged enablement sequence for unified runtime, self-healing, and Upwork adapter.
- Add telemetry counters/dimensions for blocker categories and recovery outcomes.
- Publish operator runbook for detection, triage, and rollback.

## Non-goals

- No new browser capability implementation.
- No extension of iOS notification scope in this sprint.
- No redesign of external dashboards beyond required dimensions.

## Dependencies

- Upstream: LOBSTER2-010, LOBSTER2-011, plus feature tickets 001-009.
- Downstream: none (sprint closeout ticket).

## Files/modules likely touched (exact paths)

- `margot-backend/app/config.py`
- `margot-backend/app/main.py`
- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_control/orchestrator.py`
- `margot-backend/app/routers/chat.py`
- `margot-backend/scripts/lobster2_scorecard.py`
- `margot-backend/docs/runbooks/lobster2-operations.md`
- `margot-backend/tests/test_ralph_loop.py`

## Data/contracts/events affected

- New flags: `ENABLE_UNIFIED_SKILL_RUNTIME`, `ENABLE_BROWSER_SELF_HEALING`, `ENABLE_UPWORK_ADAPTER`.
- Telemetry dimensions: `domain`, `failure_code`, `retriable`, `candidate_status`, `recovery_attempts`, `runtime`.
- Scorecard contract: per-pack pass rates, blocker histogram, promotion precision, regression delta.

## Acceptance criteria (pass/fail)

- Pass: on-call can identify blocker cause category within 5 minutes using telemetry and runbook steps.
- Pass: rollout stages (staging -> canary -> full) are executable with documented rollback commands.
- Pass: scorecard script outputs release-ready summary from latest eval artifacts.
- Fail: critical failure occurs without mapped telemetry category or rollback guidance.
