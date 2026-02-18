# CLEANUP-06: High-Confidence Dead Code Removal (Phase 2)

**Priority**: P0 — Run after CLEANUP-01 and CLEANUP-05, before LOBSTER-01  
**Estimated Time**: 1-2 hours  
**Risk**: LOW — removals are currently unwired in runtime

---

## Objective

Remove dead modules that are high-confidence unwired leftovers and are not yet explicitly removed by CLEANUP-01.

This ticket focuses on files that currently appear to be referenced only by tests or themselves, not by production runtime paths.

---

## Scope

### Files to Remove

1. `app/services/sms_service.py`
2. `app/services/sheets_formatter.py`
3. `app/services/ga4_query_helper.py`
4. `app/mcp/tools/skill_tools.py`

### Test/Doc Cleanup Expected

Remove or rewrite tests that only validate removed modules:

- `tests/test_sms_service.py`
- `tests/test_sheets_formatter.py`
- `tests/test_ga4_query_helper.py`
- `tests/test_skill_tools.py`
- integration/e2e tests that import `app.mcp.tools.skill_tools` directly

---

## Evidence (Current State)

### 1) `sms_service.py`

- No runtime wiring found outside tests/self.
- References Twilio settings fields not present in current settings model (`settings.twilio_*`).

### 2) `sheets_formatter.py`

- No runtime imports found outside tests.
- File is Scout-specific (`SCOUT_COLUMNS`) and appears to be a leftover after Scout removal.

### 3) `ga4_query_helper.py`

- No runtime imports found outside tests.
- Large helper implementation exists but is not on the active GA4 execution path.

### 4) `skill_tools.py`

- Runtime skill tool schemas/dispatch already live in:
  - `app/mcp/tool_definitions.py` (defines `get_skill_tools()` inline — NOT imported from `skill_tools.py`)
  - `app/mcp/tool_router.py`
- `app/mcp/tools/skill_tools.py` is **confirmed test-only**: zero imports from `app/` code. Only referenced by `tests/test_skill_tools.py`, `tests/e2e/test_scout_with_skills.py`, and `tests/integration/test_skills_integration.py`.
- **CLEANUP-05 A1 verification** (2026-02-17): `grep -r "from app.mcp.tools.skill_tools\|from app.mcp.tools import skill_tools" app/` returns zero results. Safe to delete alongside its test files.

---

## Procedure

### Step 1: Re-verify references (repo-wide)

Before deletion, run reference checks across:

- `app/`
- `tests/`
- `scripts/`

and dynamic import/string patterns:

```bash
rg "sms_service|sheets_formatter|ga4_query_helper|skill_tools" app tests scripts
rg "importlib\.import_module|__import__|getattr\(.*['\"]" app tests scripts
```

### Step 2: Delete files + dependent tests

Delete the four modules and their dedicated tests. Remove imports/usages from any integration/e2e tests that only exist for these paths.

### Step 3: Update docs/tests that claim these features are active

If docs mention these modules as live runtime paths, remove or mark historical.

---

## Verification

1. `python -c "from app.main import app"` passes.
2. `pytest tests/ -x --tb=short` passes (or scoped suites, if cleanup branch intentionally trims test surface).
3. `rg` returns zero references to removed modules in `app/`.
4. No import errors on startup:
   `uvicorn app.main:app --host 0.0.0.0 --port 8000`

---

## Out of Scope

- Router/module cleanup already tracked in CLEANUP-01 (e.g., `app/routers/research.py`, backup MCP server files).
- Loose-wire/drift fixes that require rewiring rather than deletion (handled separately).
