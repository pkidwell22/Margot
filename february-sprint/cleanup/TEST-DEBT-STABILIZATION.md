# TEST-DEBT-01: Unit Test Baseline Stabilization (26 Failures)

**Priority**: P1 - Unblocks reliable CI signal for post-cleanup tickets  
**Estimated Time**: 6-10 hours  
**Risk**: LOW-MEDIUM - mostly test-only fixes, with minimal behavior adjustments when tests are stale

---

## Objective

Stabilize the backend unit-test baseline from `1037 passed / 26 failed` (excluding `tests/e2e` and `tests/integration`) to either:

1. **0 failing unit tests**, or
2. **0 unexpected failures** with explicit, justified `skipif` guards for environment-dependent cases.

This ticket removes test noise so future cleanup and LOBSTER tickets have a trustworthy regression signal.

---

## Baseline (Current Failure Set)

Source command:

```bash
./venv/bin/python -m pytest tests/ --tb=short --ignore=tests/e2e --ignore=tests/integration -q
```

Current failures by file:

- `tests/test_browser_google_account_context.py` (1)
- `tests/test_coding_agent.py` (6)
- `tests/test_coding_rag.py` (1)
- `tests/test_drive_tools.py` (3)
- `tests/test_episodic_memory.py` (1)
- `tests/test_github_mcp.py` (1)
- `tests/test_image_service.py` (1)
- `tests/test_memory_manager.py` (1)
- `tests/test_procedural_memory.py` (5)
- `tests/test_semantic_memory.py` (3)
- `tests/test_sheets_tools.py` (1)
- `tests/unit/deep_research_v2/test_researcher_agent.py` (2)

Total: **26 failures**

---

## Scope

### Phase 1: Environment-gate tests that require external runtime

Add strict `skipif` markers for tests that are inherently env-dependent in local CI:

- `tests/test_github_mcp.py` (requires `GITHUB_TOKEN`)
- `tests/test_browser_google_account_context.py` (requires reachable CDP/Chrome endpoint)

Rules:

- Skip reasons must name the missing requirement.
- Prefer per-test skips over whole-file skips unless every test in file depends on that env.

### Phase 2: Update stale expectations to current behavior

Align tests to actual runtime behavior where implementation is correct and tests drifted:

- `tests/test_coding_agent.py` (tool count, sandbox path assumptions, timeout unit expectations)
- `tests/test_image_service.py` (model name now `gemini-3-pro-image-preview`)
- `tests/unit/deep_research_v2/test_researcher_agent.py` (model/config expectations)

### Phase 3: Fix DB isolation and deterministic assertions

Address failures caused by shared rows or reused IDs between tests:

- `tests/test_coding_rag.py`
- `tests/test_procedural_memory.py`
- `tests/test_episodic_memory.py`
- `tests/test_semantic_memory.py`
- `tests/test_memory_manager.py`

Expected changes:

- Use unique IDs (`uuid4`) per test where collisions occur.
- Add explicit cleanup/rollback in fixtures.
- Avoid assertions that depend on global row counts when prior runs may leave data.

### Phase 4: Harden brittle mocks for Google tools tests

- `tests/test_drive_tools.py`
- `tests/test_sheets_tools.py`

Adjust mocks to match current call patterns and response object shapes.

---

## Execution Order

1. Add env guards (fastest, isolates non-deterministic failures)
2. Fix stale expectations (quick deterministic wins)
3. Fix DB isolation (largest source of flaky count assertions)
4. Fix Drive/Sheets mock brittleness
5. Run full unit baseline and update known-failures doc

---

## Verification Plan

Use `pipefail` when piping output to avoid false success from `tail`:

```bash
set -o pipefail
```

Per-phase commands:

```bash
# quick targeted passes
./venv/bin/python -m pytest tests/test_github_mcp.py tests/test_browser_google_account_context.py -q
./venv/bin/python -m pytest tests/test_coding_agent.py tests/test_coding_rag.py tests/test_image_service.py tests/unit/deep_research_v2/test_researcher_agent.py -q
./venv/bin/python -m pytest tests/test_procedural_memory.py tests/test_episodic_memory.py tests/test_semantic_memory.py tests/test_memory_manager.py -q
./venv/bin/python -m pytest tests/test_drive_tools.py tests/test_sheets_tools.py -q

# final baseline gate
./venv/bin/python -m pytest tests/ --tb=short --ignore=tests/e2e --ignore=tests/integration -q
```

---

## Acceptance Criteria

- [ ] Unit baseline command reports **0 failures** OR only intentional env-guarded skips.
- [ ] No unexplained `xfail` markers introduced.
- [ ] New skips include explicit reason strings (missing env or runtime dependency).
- [ ] `KNOWN-TEST-FAILURES.md` is updated to reflect post-ticket reality (ideally zero known unit failures).

---

## Out of Scope

- `tests/e2e/**` (service orchestration, long-running workflows)
- `tests/integration/**` that require live external systems
- Feature rewiring or production behavior changes unrelated to test correctness
