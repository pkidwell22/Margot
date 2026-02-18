# LOBSTER2 Ticket Board

Implementation note: concrete, non-ambiguous execution details are locked in `LOBSTER2-IMPLEMENTATION-CONTRACT.md`, including the autonomy uplift integrated into tickets 001-012 (no separate LOBSTER3 split).

## LOBSTER2-001: Unified Skill Inventory API

Goal: one canonical loader/index for browser skills + generated skills.

Scope:
- Merge inventory logic behind `skills_manager` access pattern.
- Keep legacy calls operational via thin adapters.

Acceptance:
- Orchestrator and browser list identical skill metadata for shared skills.
- Existing skill API tests pass.

## LOBSTER2-002: Shared Skill Selection Engine

Goal: orchestrator and browser call the same selector/scoring path.

Scope:
- Remove browser-only selection drift.
- Ensure `agent_types` and token-budget logic are honored consistently.

Acceptance:
- Same task/url input yields consistent skill selection across both agents.

## LOBSTER2-003: Skill Capability Enforcement

Goal: enforce `allowed_tools` and policy constraints with auditable behavior.

Scope:
- Move from permissive warning-only behavior to policy mode:
  - monitor mode (default)
  - enforce mode (flagged)

Acceptance:
- Out-of-policy tool attempts are explicitly reported and logged.

## LOBSTER2-004: Browser Failure Taxonomy

Goal: deterministic, structured failure reasons.

Scope:
- Add normalized failure codes and final status payload.
- Distinguish retriable vs non-retriable blockers.

Acceptance:
- Unknown-site failure responses include one taxonomy code and one actionable message.

## LOBSTER2-005: Browser Trace Capture

Goal: capture minimal replayable traces for failed workflows.

Scope:
- Persist key loop snapshots, actions, verification outcomes, final blocker.
- Ensure PII-safe redaction where required.

Acceptance:
- Failed run can be replayed in shadow mode using stored trace.

## LOBSTER2-006: Candidate Skill Builder from Trace

Goal: turn failure traces into structured candidate skill drafts.

Scope:
- Create transformer from trace -> generation prompt -> skill draft.
- Include target domain, checkpoint list, and fallback strategy in prompt context.

Acceptance:
- At least one real failed trace generates a valid candidate skill package.

## LOBSTER2-007: Candidate Validation + Shadow Replay

Goal: only promote candidates that improve outcomes.

Scope:
- Reuse validator/test pipeline.
- Run shadow replay against original task.
- Store promotion decision and rationale.

Acceptance:
- Failed candidates stay quarantined.
- Passing candidates can be promoted via controlled flag.

## LOBSTER2-008: Upwork Adapter v1

Goal: deterministic first-class Upwork application workflow.

Scope:
- Add adapter state machine + checkpoint verifiers.
- Cover auth wall and anti-bot detection paths explicitly.

Acceptance:
- Upwork happy-path eval >= 90% in staging pack.
- Non-happy-path returns explicit blocker taxonomy.

## LOBSTER2-009: Recovery Orchestrator Loop

Goal: automate failure handling flow.

Scope:
- On repeated failure: classify -> build candidate -> validate -> shadow retry.
- Retry budget with hard stop and user-safe messaging.

Acceptance:
- Loop executes end-to-end without manual intervention in test harness.

## LOBSTER2-010: Eval Harness and Scenario Packs

Goal: reliability is measured, not anecdotal.

Scope:
- Add scenario packs for LinkedIn, Upwork, and unknown domain failures.
- Emit success rate, retries, and blocker breakdown.

Acceptance:
- Single command produces a report and pass/fail verdict.

## LOBSTER2-011: CI/Pre-Release Quality Gates

Goal: prevent regressions from shipping.

Scope:
- Gate on minimum scenario success thresholds.
- Block merge when blocker classification quality drops.

Acceptance:
- Gate fails when thresholds are below target.

## LOBSTER2-012: Rollout, Telemetry, and Runbook

Goal: safe production operation and fast debugging.

Scope:
- Add dashboard-level counters and alerting dimensions.
- Publish operator runbook for each blocker class.

Acceptance:
- On-call can identify cause category from telemetry in < 5 minutes.
