# LOBSTER2 Operations Runbook

## 1. Rollout Sequence

LOBSTER2 uses three feature flags in `app/config.py` (env vars):

| Flag | Env Var | Default |
|------|---------|---------|
| `enable_unified_skill_runtime` | `ENABLE_UNIFIED_SKILL_RUNTIME` | `false` |
| `enable_browser_self_healing` | `ENABLE_BROWSER_SELF_HEALING` | `false` |
| `enable_upwork_adapter` | `ENABLE_UPWORK_ADAPTER` | `false` |

### Stages

| Stage | unified | healing | upwork | Mode String |
|-------|---------|---------|--------|-------------|
| **Baseline** | false | false | false | `baseline` |
| **Staging** | true | false | false | `staging` |
| **Canary** | true | true | false | `canary` |
| **Full** | true | true | true | `full` |

Any other combination produces `custom` (indicates misconfiguration).

### Promotion Path

```
baseline -> staging -> canary -> full
```

1. Enable `enable_unified_skill_runtime=true`, restart backend.
2. Run eval + gate for `stage1`. Confirm gate passes.
3. Enable `enable_browser_self_healing=true`, restart backend.
4. Run eval + gate for `stage2`. Confirm gate passes.
5. Enable `enable_upwork_adapter=true`, restart backend.
6. Run eval + gate for `production` (requires 2 consecutive passes + enforce-mode evidence).

Verify rollout mode at startup by checking for the structured log event:
```
[LOBSTER2] {"event": "lobster2.rollout.flags", "enable_unified_skill_runtime": true, ...}
```

---

## 2. Rollback Rule

**Fixed rollback order** (reverse of promotion):

1. Disable `enable_browser_self_healing=false` first
2. Then disable `enable_upwork_adapter=false`
3. Then disable `enable_unified_skill_runtime=false`

Restart the backend after each flag change. This ensures dependent subsystems are torn down before their foundations.

**Emergency full rollback:**
```bash
# Set all three to false in .env, then restart
ENABLE_UNIFIED_SKILL_RUNTIME=false
ENABLE_BROWSER_SELF_HEALING=false
ENABLE_UPWORK_ADAPTER=false
```

---

## 3. Five-Minute Triage Flow

When a browser run fails, check the `browser.failure.classified` log event for `failure_code`:

### `auth_required`
- **Cause**: Login page or session expired.
- **Action**: Re-authenticate the browser session manually. Check cookie/session state.
- **Retriable**: No (non-retriable stop).

### `captcha_blocked`
- **Cause**: CAPTCHA or bot detection triggered.
- **Action**: Solve CAPTCHA manually, then retry. Consider IP rotation or rate limiting.
- **Retriable**: No.

### `permission_blocked`
- **Cause**: Site returned 403 or permission-denied page.
- **Action**: Verify account permissions for the target resource.
- **Retriable**: No.

### `navigation_loop`
- **Cause**: Max iterations hit or stuck in redirect cycle.
- **Action**: Check if selectors changed. Review `checkpoint` field for last known good state. Consider increasing `max_iterations` if the task genuinely needs more steps.
- **Retriable**: Yes (bounded retry).

### `form_validation_blocked`
- **Cause**: Required fields not filled or validation errors on form.
- **Action**: Check recorded flow for missing field mappings. Verify placeholder resolution.
- **Retriable**: Yes (bounded retry).

### `ui_not_found`
- **Cause**: Expected UI element not present.
- **Action**: Check if site layout changed. Verify skill selectors/anchors. Check page load timing.
- **Retriable**: Yes (bounded retry).

### Quick diagnostic commands
```bash
# Check recent failure events
grep "browser.failure.classified" /path/to/logs | tail -5

# Check recovery attempts
grep "browser.recovery" /path/to/logs | tail -10

# Check candidate decisions
grep "browser.candidate.decision" /path/to/logs | tail -5
```

---

## 4. Unattended Operation Mode

### Event-Triggered Pipeline

```
Eval Run -> Gate Evaluation -> Scorecard Generation -> Alert/Escalation
```

1. **Eval run** produces report at `test-artifacts/lobster2/evals/<run_id>.json`
2. **Gate runner** evaluates report against stage thresholds, writes artifact to `test-artifacts/lobster2/gates/`
3. **Scorecard** summarises eval + gate into operator-facing report

### Safe-Stop Behavior

The recovery orchestrator enforces:
- **Max recovery attempts**: Configurable via `MAX_RECOVERY_ATTEMPTS` (default: 2)
- **Non-retriable codes**: `captcha_blocked`, `auth_required`, `permission_blocked` cause immediate stop
- **Budget compliance**: Retry count is tracked per-run and never exceeds the configured maximum

### Escalation Flow

1. Check `release_ready` field in scorecard output
2. If `false`, inspect `release_blockers` for specific issues
3. If gate failed, check `failed_checks` in gate artifact
4. If metrics missing, verify eval harness ran all scenario packs

---

## 5. Commands Reference

### Run Evaluations
```bash
cd margot-backend

# Run eval with stage gate
./venv/bin/python scripts/run_lobster2_evals.py --stage-gate stage2

# Run eval for production
./venv/bin/python scripts/run_lobster2_evals.py --stage-gate production
```

### Run Quality Gates
```bash
# Evaluate gate for stage2
./venv/bin/python scripts/run_lobster2_gates.py --stage stage2 --report test-artifacts/lobster2/evals/latest.json

# Evaluate gate for production
./venv/bin/python scripts/run_lobster2_gates.py --stage production --report test-artifacts/lobster2/evals/latest.json
```

### Generate Scorecard
```bash
# Text output (default)
./venv/bin/python scripts/lobster2_scorecard.py --stage stage2

# JSON output
./venv/bin/python scripts/lobster2_scorecard.py --stage stage2 --format json

# Custom report path
./venv/bin/python scripts/lobster2_scorecard.py --eval-report path/to/report.json --stage stage2
```

### Toggle Flags and Restart
```bash
# Edit .env file
vim margot-backend/.env

# Restart backend
./venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Verify rollout mode in startup logs
grep "lobster2.rollout.flags" /path/to/logs
```

### Run Tests
```bash
# Core regression suite
./venv/bin/pytest tests/test_skills_manager.py tests/test_skills_selector.py tests/test_skills_api.py tests/integration/test_skills_integration.py -q

# Browser control tests
./venv/bin/pytest tests/test_ralph_loop.py tests/test_browser_planner_v2.py tests/test_browser_easy_apply_verification.py -q

# Scorecard tests
./venv/bin/pytest tests/test_lobster2_scorecard.py -v
```
