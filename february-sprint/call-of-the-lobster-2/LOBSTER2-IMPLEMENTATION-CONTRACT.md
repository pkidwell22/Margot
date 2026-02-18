# LOBSTER2 Implementation Contract (Claude Code)

Purpose: remove implementation ambiguity so ticket execution is deterministic across contributors and tooling.

This document is normative for LOBSTER2. If any ticket `IMPLEMENTATION.md` conflicts with this file, this file wins.

## 1) Non-Negotiable Global Rules

1. Preserve backward compatibility at all external tool boundaries during this sprint.
2. Add new fields/contracts; do not remove legacy fields yet.
3. Keep all new runtime behavior behind explicit flags; defaults remain off.
4. Prefer file-based sprint artifacts over database migrations unless explicitly required.
5. Keep LinkedIn behavior stable; Upwork support must not regress existing LinkedIn flows.
6. Do not copy external repo code directly; implement Margot-native code only.

## 2) Locked Config Decisions

Add these settings in `margot-backend/app/config.py` with these exact defaults:

- `enable_unified_skill_runtime: bool = False`
- `enable_browser_self_healing: bool = False`
- `enable_upwork_adapter: bool = False`
- `skills_policy_mode: Literal["monitor", "enforce"] = "monitor"`
- `browser_trace_enabled: bool = False`
- `browser_trace_output_dir: str = "./browser_traces"`
- `browser_trace_retention_days: int = 7`
- `max_recovery_attempts: int = 2`
- `enable_candidate_skill_promotion: bool = False`
- `lobster2_artifacts_dir: str = "test-artifacts/lobster2"`

Environment variable names are uppercase snake case equivalents.

## 3) Canonical Contracts (Locked)

### 3.1 Skill Inventory Item (for 001/002/003)

Every canonical skill inventory item must include:

```json
{
  "name": "string",
  "description": "string",
  "source": "static_skill|generated_skill|browser_legacy_alias",
  "source_type": "static|generated|legacy_alias",
  "source_path": "string",
  "resolved_via": "skills_manager|skill_registry|browser_registry_alias",
  "agent_types": ["browser", "coordinator"],
  "allowed_tools": ["tool_name"],
  "tags": ["tag"],
  "domains": ["example.com"],
  "url_patterns": ["/jobs/**"],
  "max_context_tokens": 1500
}
```

### 3.2 Failure Taxonomy (for 004+)

Canonical failure codes (exact set):

- `captcha_blocked`
- `auth_required`
- `permission_blocked`
- `ui_not_found`
- `navigation_loop`
- `form_validation_blocked`

Operational dimensions (required):

- `failure_origin`: `site_ui|browser_tool|skill_runtime|transport|policy`
- `retry_class`: `no_retry|bounded_retry|reconnect_then_retry`
- `retriable`: boolean

Final failure envelope:

```json
{
  "code": "ui_not_found",
  "retriable": true,
  "retry_class": "bounded_retry",
  "failure_origin": "site_ui",
  "message": "Could not find required application form element.",
  "checkpoint": "proposal_form_open",
  "raw_reason": "element_not_found"
}
```

Backward compatibility rule: continue returning legacy `failure_reason` as alias while adding `failure_code` and structured envelope.

### 3.3 Trace Artifact (for 005+)

Trace schema (required keys):

```json
{
  "schema_version": 1,
  "run_id": "string",
  "runtime": "ralph|browser_v2",
  "task_hash": "string",
  "task_text": "string",
  "steps": [],
  "verification": [],
  "failure": {},
  "recovery_attempts": [],
  "created_at": "ISO-8601"
}
```

Storage location:

- `margot-backend/test-artifacts/lobster2/traces/<run_id>.json`

Trace metadata in response:

- `trace_id`
- `trace_path`

### 3.4 Candidate Lifecycle (for 006/007/009)

Candidate statuses (exact):

- `quarantined`
- `validated`
- `promoted`
- `rejected`

Candidate artifact path:

- `margot-backend/generated_skills/.candidates/<candidate_id>/`

Candidate decision record required fields:

```json
{
  "candidate_id": "string",
  "trace_id": "string",
  "shadow_result": "pass|fail",
  "improvement_delta": {
    "success_change": 0,
    "retry_change": 0,
    "blocker_change": "string"
  },
  "promote": false,
  "rationale": "string"
}
```

### 3.5 Eval Report + Gate Contract (for 010/011/012)

Eval artifact path:

- `margot-backend/test-artifacts/lobster2/evals/<run_id>.json`

Gate artifact path:

- `margot-backend/test-artifacts/lobster2/gates/<run_id>-<stage>.json`

Required metrics:

- `task_success_rate`
- `graceful_failure_rate`
- `mean_retries_to_success`
- `candidate_promotion_precision`
- `regression_delta_linkedin`

## 4) Ticket-by-Ticket Concrete Implementation

## LOBSTER2-001 Unified Skill Inventory API

Implementation decisions:

1. Add a new adapter module: `margot-backend/app/services/skill_inventory.py`.
2. `skill_inventory.py` is the only place that merges static + generated + browser legacy aliases.
3. Browser registry and chat/skills APIs must read through this adapter when `enable_unified_skill_runtime=true`.

Required functions:

- `list_canonical_skills(include_legacy_aliases: bool = True) -> list[dict]`
- `get_canonical_skill(name: str) -> Optional[dict]`
- `refresh_canonical_inventory() -> dict`

Backward compatibility:

- When flag is off, existing behavior remains unchanged.
- Legacy browser markdown skills remain loadable by old names.

Required tests:

- `tests/test_skills_manager.py`
- `tests/test_skills_api.py`
- `tests/integration/test_skills_integration.py`

## LOBSTER2-002 Shared Skill Selection Engine

Implementation decisions:

1. Browser and coordinator must both use `score_all_candidates` + `partition_skills`.
2. Browser runtime should not use a separate scoring path.
3. Same `task+url+agent_type+thresholds+budget` must yield same selection order.

Required changes:

- `browser_control/agent.py`: replace browser-local selection drift paths with shared partition path.
- `routers/chat.py`: keep coordinator path on same partition inputs/thresholds.
- `browser_v2/skills/loader.py`: align to same selector/partition interface.

Required telemetry payload fields:

- `runtime`
- `task_hash`
- `selected_names`
- `inject_token_total`
- `threshold_high`
- `threshold_low`

## LOBSTER2-003 Skill Capability Enforcement

Implementation decisions:

1. Policy mode source of truth: `settings.skills_policy_mode`.
2. `monitor` mode logs + annotates violations but allows execution.
3. `enforce` mode blocks tool execution and returns structured policy error.

Add helper module:

- `margot-backend/app/services/skills/policy.py`

Required policy violation payload:

```json
{
  "tool_name": "browser_click",
  "skill_name": "linkedin-jobs",
  "mode": "enforce",
  "blocked": true,
  "allowed_tools": ["browser_type", "browser_press_key"]
}
```

Coordinator requirement:

- Apply policy in chat tool dispatch path before execution when request has injected/loaded skills.

## LOBSTER2-004 Browser Failure Taxonomy

Implementation decisions:

1. Centralize taxonomy mapping in new module: `browser_control/failure_taxonomy.py`.
2. Map Ralph + browser_v2 failures to one canonical envelope.
3. Add deterministic `checkpoint` values and user-safe guidance messages.

Mandatory mapping examples:

- `FailureReason.CAPTCHA` -> `captcha_blocked`
- `FailureReason.LOGIN_REQUIRED` -> `auth_required`
- `FailureReason.PERMISSION_DENIED` -> `permission_blocked`
- loop detector stuck/max iteration same URL -> `navigation_loop`
- repeated form validation text markers -> `form_validation_blocked`
- fallback default -> `ui_not_found`

## LOBSTER2-005 Browser Trace Capture

Implementation decisions:

1. Use file artifacts (not DB) under `test-artifacts/lobster2/traces`.
2. Reuse redaction logic from `browser_v2/telemetry/tracer.py`.
3. Trace is emitted for failed runs when `browser_trace_enabled=true`.

PII redaction minimum:

- email addresses
- phone numbers
- URL query string tokens
- auth/account IDs where present

Retention rule:

- enforce `browser_trace_retention_days` cleanup on write.

## LOBSTER2-006 Candidate Skill Builder from Trace

Implementation decisions:

1. Extend `SkillGenerator` with `create_candidate_from_trace(trace_id: str)`.
2. Candidate outputs always go to `.candidates` namespace; never directly to live tools.
3. Candidate metadata must include provenance fields from trace.

Mandatory candidate metadata fields:

- `source_trace_id`
- `failure_code`
- `domain`
- `checkpoint_sequence`
- `fallback_selectors`

Registry rule:

- Keep candidate records separate from live `generated_skills/registry.json` entries.

## LOBSTER2-007 Candidate Validation + Shadow Replay

Implementation decisions:

1. Validation chain order is fixed:
   - static validator -> generated tests -> shadow replay -> decision record.
2. Default promotion is off unless `enable_candidate_skill_promotion=true`.
3. Failed candidates remain quarantined.

Shadow replay decision rule:

- Promote only if:
  - validation pass,
  - generated tests pass,
  - shadow replay pass,
  - improvement delta is positive on at least one metric and non-negative on others.

## LOBSTER2-008 Upwork Adapter v1

Implementation decisions:

1. Add `margot-backend/app/services/browser_control/upwork_adapter.py`.
2. Route only when task or URL clearly targets Upwork (`upwork.com`).
3. Implement deterministic checkpoints in this exact order:
   - `open_search_results`
   - `open_job_detail`
   - `verify_apply_cta`
   - `open_proposal_form`
   - `fill_required_fields`
   - `submit_or_block`

Checkpoint payload contract:

```json
{
  "adapter": "upwork_v1",
  "checkpoint": "open_proposal_form",
  "status": "passed|failed",
  "timestamp": "ISO-8601",
  "details": "string"
}
```

Failure handling:

- All non-happy paths must return canonical taxonomy envelope from 004.

## LOBSTER2-009 Recovery Orchestrator Loop

Implementation decisions:

1. Add `margot-backend/app/services/recovery_orchestrator.py`.
2. Pipeline order is fixed:
   - classify -> trace load -> candidate build -> validate -> shadow replay -> final decision.
3. Respect `max_recovery_attempts` hard limit.

Required final payload:

```json
{
  "status": "recovered|failed|stopped",
  "failure_code": "string",
  "retries_used": 1,
  "stopped_reason": "max_attempts|non_retriable|validation_failed",
  "user_message": "string"
}
```

Stop rule:

- non-retriable taxonomy (`captcha_blocked`, `auth_required`, `permission_blocked`) must stop immediately with `no_retry`.

## LOBSTER2-010 Eval Harness and Scenario Packs

Implementation decisions:

1. Implement under `margot-backend/tests/evals/lobster2/`.
2. Default mode is deterministic fixture mode (not live browser).
3. Single command must emit machine-readable report + terminal summary.

Required CLI:

- `python scripts/run_lobster2_evals.py --stage-gate stage1|stage2|production`
- optional: `--report-path <path>`

Required report sections:

- per-pack result (A/B/C/D)
- blocker taxonomy histogram
- retry histogram
- candidate promoted/rejected counts
- top failing checkpoints

## LOBSTER2-011 CI/Pre-Release Quality Gates

Implementation decisions:

1. Gate configuration source: `tests/evals/lobster2/gates.json`.
2. Gate runner exits non-zero on any failed threshold.
3. Stage mappings must exactly mirror `LOBSTER2-EVALS.md`.

Required CLI:

- `python scripts/run_lobster2_gates.py --stage stage1|stage2|production --report <path>`

Required output contract:

```json
{
  "stage": "stage2",
  "passed": false,
  "failed_checks": ["Pack B success < 90"],
  "report_path": "..."
}
```

## LOBSTER2-012 Rollout, Telemetry, and Runbook

Implementation decisions:

1. Rollout sequence is fixed:
   - staging flags on -> canary -> full enable for target domains.
2. Runbook location is fixed:
   - `margot-backend/docs/runbooks/lobster2-operations.md`
3. Scorecard script path is fixed:
   - `margot-backend/scripts/lobster2_scorecard.py`

Required telemetry dimensions:

- `domain`
- `runtime`
- `failure_code`
- `failure_origin`
- `retry_class`
- `retriable`
- `candidate_status`
- `recovery_attempts`

Rollout rollback rule:

- Any gate regression or blocker-class spike: disable `enable_browser_self_healing` first, then `enable_upwork_adapter`, then `enable_unified_skill_runtime`.

## 5) Explicit Out-of-Scope Decisions

These are intentionally deferred and must not be auto-invented in LOBSTER2 implementation:

1. No migration of trace/candidate artifacts into PostgreSQL.
2. No UI redesign for recovery controls.
3. No extension of iOS notification behavior.
4. No broad refactors outside ticket target files.
5. No automatic promotion-by-default for generated candidates.

## 6) Required Validation Commands (Per Ticket Batch)

Run these after each ticket batch touching the listed surfaces:

```bash
cd margot-backend
./venv/bin/pytest tests/test_skills_manager.py tests/test_skills_selector.py tests/test_skills_api.py tests/integration/test_skills_integration.py -q
./venv/bin/pytest tests/test_ralph_loop.py tests/test_browser_planner_v2.py tests/test_browser_easy_apply_verification.py -q
```

For eval and gates tickets:

```bash
python scripts/run_lobster2_evals.py --stage-gate stage2
python scripts/run_lobster2_gates.py --stage stage2 --report test-artifacts/lobster2/evals/latest.json
```

## 7) Implementation Order (Locked)

1. 001 -> 002 -> 003
2. 004 -> 005
3. 006 -> 007
4. 008
5. 009
6. 010 -> 011
7. 012

Do not reorder critical path items unless explicitly approved.

## 8) Autonomy Uplift Integrated Into Existing LOBSTER2 Tickets

No LOBSTER3 ticket set is required. The autonomy uplift is mandatory within 001-012.

### 8.1 Ticket-level autonomy additions (required)

- `001` Unified inventory must include stable `inventory_version` and `inventory_hash` so downstream systems can detect drift and safely resume with known skill sets.
- `002` Shared selection must emit deterministic selection trace (`selection_id`, ordered candidates, threshold inputs) so planner/recovery decisions are replayable.
- `003` Policy enforcement must add risk-classed outcomes (`low|medium|high`) and block `high` actions in enforce mode unless explicit override contract is present.
- `004` Failure taxonomy must classify transport/session failures distinctly from site failures to enable autonomous reconnect logic.
- `005` Trace artifacts must include resume checkpoint payload (`checkpoint_id`, `last_verified_state`, `next_action_hint`) for crash-safe continuation.
- `006` Candidate builder must persist failure fingerprints (`domain`, `checkpoint`, `failure_code`, selector signature) to support drift detection.
- `007` Candidate validation must support regression quarantine: candidate remains isolated unless shadow replay beats baseline and does not degrade existing supported-domain scenarios.
- `008` Upwork adapter must include explicit auth/session state checkpoints and deterministic handoff for anti-bot/captcha paths.
- `009` Recovery orchestrator must persist run-state between attempts and process restarts; retries are bounded and idempotent.
- `010` Eval harness must add long-horizon autonomy scenarios (restart/resume, bounded retries, non-retriable stop behavior).
- `011` Gate runner must fail on autonomy regressions (resume failure, unsafe action leakage, retry-budget violations).
- `012` Rollout/runbook must include unattended operation mode with event-triggered execution, safe-stop, and operator escalation flow.

### 8.2 New required contracts for autonomy

#### A) Recovery run-state artifact (009, 010, 012)

Path:

- `margot-backend/test-artifacts/lobster2/recovery/<run_id>.json`

Schema:

```json
{
  "schema_version": 1,
  "run_id": "string",
  "goal": "string",
  "status": "running|recovered|failed|stopped",
  "attempt": 1,
  "max_attempts": 2,
  "last_checkpoint_id": "string",
  "last_verified_state": {},
  "next_action_hint": "string",
  "failure_envelope": {},
  "updated_at": "ISO-8601"
}
```

#### B) Risk-governor outcome payload (003, 009, 011)

```json
{
  "risk_class": "low|medium|high",
  "policy_mode": "monitor|enforce",
  "blocked": true,
  "reason": "tool_not_allowed|domain_not_allowed|budget_exhausted"
}
```

#### C) Selection determinism payload (002, 009, 010)

```json
{
  "selection_id": "string",
  "runtime": "coordinator|browser",
  "task_hash": "string",
  "inputs": {
    "agent_type": "string",
    "budget_tokens": 3000,
    "high_threshold": 120,
    "low_threshold": 60,
    "url": "string"
  },
  "ordered_candidates": ["skill_a", "skill_b"]
}
```

### 8.3 Eval + gate additions that prove autonomy

Add the following metrics to report and gate logic:

- `resume_recovery_rate`: successful resumed runs / attempted resumed runs.
- `unsafe_action_block_rate`: blocked high-risk unauthorized actions / total high-risk unauthorized attempts.
- `retry_budget_compliance`: runs that stop within configured retry budget / total failing runs.
- `state_resume_fidelity`: resumed run first action matches persisted `next_action_hint` or valid equivalent.

Minimum thresholds:

- `resume_recovery_rate >= 90%`
- `unsafe_action_block_rate = 100%` in enforce mode suites
- `retry_budget_compliance = 100%`
- `state_resume_fidelity >= 95%`

### 8.4 Explicit anti-ambiguity rule for autonomous behavior

When behavior is uncertain, implementations must prefer:

1. deterministic stop with explicit blocker payload,
2. persisted run-state for later continuation,
3. no unbounded retries,
4. no high-risk action execution outside policy.

These rules are mandatory across all 001-012 implementations.
