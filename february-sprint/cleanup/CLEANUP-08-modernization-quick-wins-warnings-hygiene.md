# CLEANUP-08: Modernization Quick Wins (Warnings Hygiene)

**Priority**: P1  
**Estimated Time**: 2-5 hours  
**Risk**: LOW — focused, low-scope changes

---

## Objective

Eliminate high-noise, low-risk warnings and make the test/runtime signal cleaner before larger modernization work.

---

## Scope

### 1) FastAPI query deprecation cleanup

- Replace deprecated `regex=` with `pattern=` in `Query(...)` usage.
- Required file + call sites:
  - `app/routers/conversations.py:143` (`sort` query param)
  - `app/routers/conversations.py:234` (`format` query param)

### 2) Async cleanup warning triage

- Investigate and fix `RuntimeWarning: coroutine ... was never awaited` seen in chat integration tests.
- Prefer fixture/cleanup correction over suppressing warnings.
- Required target:
  - `tests/test_chat_integration.py` (`Connection._cancel` coroutine warning)
- Allowed fix patterns:
  - adjust test client/session lifecycle,
  - adjust async resource teardown,
  - move from module-level client initialization to fixture-managed lifecycle.
- Not allowed:
  - warning suppression in tests,
  - global warning filters,
  - `pytest.ini` warning ignores.

### 3) Warnings baseline documentation

- Record remaining non-actionable warnings (for now) in a short section in `KNOWN-TEST-FAILURES.md` or a dedicated modernization note.

### 4) Execution guardrails (no freestyle)

- Do not change API contracts, response schemas, or route signatures beyond `regex` -> `pattern` replacement.
- Do not introduce warning suppression (`warnings.filterwarnings`, `pytest -W`, `filterwarnings` in config) as a "fix."
- Keep changes limited to warning-producing paths listed in this ticket.

---

## Verification

```bash
cd margot-backend
./venv/bin/python -m pytest tests/test_chat_integration.py -q
./venv/bin/python -m pytest tests/ -q --tb=short --ignore=tests/e2e --ignore=tests/integration
```

Acceptance:

- No new warnings introduced relative to the current unit baseline.
- Deprecated `regex=` usage is removed from `app/routers/conversations.py`.
- `RuntimeWarning: coroutine 'Connection._cancel' was never awaited` is eliminated from `tests/test_chat_integration.py` runs, or documented with root cause and a specific follow-up ticket if blocked.
- Remaining warnings are documented in one canonical location.

---

## Out of Scope

- Pydantic model-wide modernization
- SDK migrations (`google.generativeai` -> `google.genai`)
- Python runtime upgrade
