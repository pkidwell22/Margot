# LOBSTER2 Execution Plan (6 Days)

This is an aggressive plan for a < 1 week sprint.

## Working Model

- Daily cadence: 2 blocks (6h + 6h).
- Every day ends with: green tests for changed surfaces + checkpoint notes.
- No broad refactors outside ticket scope.
- Implementation details are locked by `LOBSTER2-IMPLEMENTATION-CONTRACT.md`.

## Day 0.5 (Prep, 4-6h)

Objective: freeze baseline and wire sprint scaffolding.

- Confirm baseline tests pass for skills and browser paths.
- Add sprint flags (default off) for new behavior:
  - `ENABLE_BROWSER_SELF_HEALING`
  - `ENABLE_UNIFIED_SKILL_RUNTIME`
  - `ENABLE_UPWORK_ADAPTER`
- Create minimal telemetry/event schema for browser failures.

Exit criteria:
- Baseline test snapshot captured.
- Flags present and documented.

## Day 1 (Unified Skill Runtime Core)

Objective: one canonical skill inventory and selection path.

- Unify generated skills and browser skill registry under one manager API.
- Make orchestrator and browser both use shared selection and metadata.
- Preserve compatibility with current `enable_skills_v2` behavior.

Target files:
- `margot-backend/app/services/skills_manager.py`
- `margot-backend/app/services/skills_selector.py`
- `margot-backend/app/services/skill_registry.py`
- `margot-backend/app/services/browser_control/skills/registry.py`

Exit criteria:
- One source of truth for skill listing/loading.
- Existing skill tests remain green.

## Day 2 (Browser Failure Intelligence)

Objective: classify failures and create structured recovery signals.

- Add failure taxonomy:
  - `captcha_blocked`
  - `auth_required`
  - `permission_blocked`
  - `ui_not_found`
  - `navigation_loop`
  - `form_validation_blocked`
- Persist structured failure traces for replay and skill generation.
- Add deterministic stop reasons instead of generic failure strings.

Target files:
- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_control/ralph_loop.py`
- `margot-backend/app/services/browser_control/verification.py`

Exit criteria:
- Browser failures emit machine-usable classification.
- Unknown-site tasks return explicit blocker reason.

## Day 3 (Upwork Adapter v1)

Objective: deterministic support for first Upwork application workflow.

- Implement domain adapter with checkpointed state machine:
  1. open search results
  2. open job detail
  3. verify apply CTA
  4. open proposal form
  5. fill required fields
  6. submit or return explicit blocker
- Integrate with existing browser tools and verification layer.
- Add adapter-specific selectors and fallback selectors.

Target files:
- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_control/orchestrator.py`
- new adapter module under `margot-backend/app/services/browser_control/`.

Exit criteria:
- Upwork apply happy path can complete in controlled tests.
- No LinkedIn regression.

## Day 4 (Closed-Loop Skill Generation)

Objective: automatic skill candidate creation from real failures.

- Build `failure -> candidate skill prompt` transformer from trace data.
- Run candidate through existing validator/test pipeline.
- Add shadow replay mode: retry task with candidate skill without auto-promoting.
- Promotion policy: promote only when replay passes threshold.

Target files:
- `margot-backend/app/services/skill_generator.py`
- `margot-backend/app/services/skill_validator.py`
- `margot-backend/app/services/skill_registry.py`
- new service module for recovery orchestration under `margot-backend/app/services/`.

Exit criteria:
- At least one failure class can auto-produce and validate a candidate skill.

## Day 5 (Eval Harness + Quality Gates)

Objective: make reliability measurable and enforceable.

- Add eval runner with scenario packs for:
  - LinkedIn apply (regression guard)
  - Upwork apply (new)
  - unknown site task (graceful failure guard)
- Add pass/fail thresholds and summary report output.
- Wire gates into CI job or scripted local gate.

Target files:
- `margot-backend/tests/` (new eval modules)
- scripts under `margot-backend/scripts/` for eval execution/reporting.

Exit criteria:
- Repeatable eval run produces success-rate metrics.

## Day 6 (Stabilize + Rollout)

Objective: production hardening and safe enablement.

- Fix top regressions from Day 5.
- Add runbook for blocker categories and operator interventions.
- Progressive rollout:
  1. staging flags on
  2. canary users
  3. full enable for target domains
- Post-sprint scorecard and known gaps.

Exit criteria:
- Feature flags + rollback paths verified.
- Reliability scorecard published.

## Critical Path

1. Unified runtime (Day 1) ->
2. Failure classification (Day 2) ->
3. Upwork adapter (Day 3) ->
4. Closed-loop generation (Day 4) ->
5. Eval gates (Day 5) ->
6. Rollout (Day 6)

If schedule slips, protect this order and de-scope non-critical UI polish first.
