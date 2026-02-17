# TEST-DEBT-01: Test Suite Stabilization

**Priority**: P2 — Quality-of-life, not blocking any feature work
**Estimated Time**: 4-6 hours
**Risk**: LOW — test-only changes, no production code modified

---

## Objective

Bring the unit test suite from ~1142 pass / ~32 fail to a clean green baseline. This enables CI gating and removes noise that obscures real regressions.

---

## Scope

### Tier 1: Delete tests for removed features (quick wins)
- `tests/test_coding_agent.py` (6 failures) — `CodingAgent` removed in CLEANUP-01
- `tests/test_coding_rag.py` (1 failure) — depends on removed coding agent

### Tier 2: Fix mock/assertion issues
- `tests/test_procedural_memory.py` (5 failures) — tag search and weighted score assertions
- `tests/test_episodic_memory.py` (1 failure) — decay importance assertion
- `tests/test_memory_manager.py` (1 failure) — empty query handling
- `tests/test_image_service.py` (1 failure) — model info assertion
- `tests/unit/deep_research_v2/test_researcher_agent.py` (2 failures) — model config expectations

### Tier 3: Guard with env-skip markers
- `tests/test_semantic_memory.py` (3 failures) — needs `OPENAI_API_KEY`
- `tests/test_github_mcp.py` (1 failure) — needs `GITHUB_TOKEN`
- `tests/test_drive_tools.py` (3 failures) — needs Google credentials
- `tests/test_sheets_tools.py` (1 failure) — needs Google credentials
- `tests/test_browser_google_account_context.py` (1 failure) — env-dependent

### Tier 4: Browser control (defer)
- `tests/test_ralph_loop.py` (4 failures) — broken LLM mock setup, noted in MEMORY.md

---

## Approach

1. **Tier 1**: Delete stale test files entirely (feature removed, tests are dead weight)
2. **Tier 2**: Fix assertions/mocks to match current code behavior
3. **Tier 3**: Add `@pytest.mark.skipif(not os.getenv("OPENAI_API_KEY"), reason="requires API key")` guards so tests skip cleanly instead of failing
4. **Tier 4**: Separate ticket — browser control test fixes require understanding the mock playwright setup

---

## Acceptance Criteria

- [ ] `./venv/bin/python -m pytest tests/ --ignore=tests/e2e --ignore=tests/integration -q` shows 0 failures
- [ ] No `@pytest.mark.skip` without a reason string
- [ ] Env-guarded tests log which env var is missing when skipped

---

## NOT in scope

- e2e tests (require running services)
- integration tests (require DB + external APIs)
- Browser control test fixes (separate scope per MEMORY.md)
