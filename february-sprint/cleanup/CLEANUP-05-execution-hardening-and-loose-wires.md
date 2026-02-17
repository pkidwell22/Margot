# CLEANUP-05: Execution Hardening + Loose Wires Audit

**Priority**: P0 — Run after CLEANUP-01, before LOBSTER-01  
**Estimated Time**: 2-3 hours  
**Risk**: LOW-MEDIUM — mostly deletions/cleanup, plus small safety fixes

---

## Objective

Close the remaining cleanup gaps discovered during ticket review:

1. Add execution guardrails so CLEANUP-01/02/04 cannot regress runtime behavior.
2. Remove or explicitly deprecate additional high-confidence dead/unwired code not currently captured by existing cleanup tickets.
3. Fix obvious configuration and tool-schema drift that creates "loose wire" behavior.

---

## Part A: Execution Guardrails (for existing cleanup tickets)

### A1) Expand import tracing scope

Current cleanup checks focus on `app/` only. Expand verification to all Python runtime surfaces:

- `app/`
- `tests/`
- `scripts/`

Also search for dynamic imports/string refs:

```bash
rg "importlib\.import_module|__import__|getattr\(.*['\"]" app tests scripts
```

Any file slated for deletion must have zero references in all three areas, or be deleted together with all dependents.

### A2) Test replacement atomicity

Do not leave temporary coverage gaps.

- If `tests/test_coordinator_prompts.py` is deleted in CLEANUP-01, replacement tests from CLEANUP-02 must land in the **same PR**.
- If replacement tests are not ready, postpone deletion.

### A3) Prompt builder lifecycle rules

Define and document strict rules in `coordinator_prompts.py` and CLEANUP-02 acceptance criteria:

- `SYSTEM_PROMPT` remains static per process for cache stability.
- `register_section()` is startup-time only unless prompt rebuild is explicitly triggered.
- runtime section registration must not silently affect active requests.

### A4) Prompt reload safety and auth

For `/api/admin/reload-prompt` and `/api/admin/prompt-sections`:

- Require admin authorization (same policy used by other admin mutation endpoints).
- Use lock/atomic swap semantics when replacing `chat.SYSTEM_PROMPT`.
- Log actor + timestamp for auditability.

### A5) Heartbeat migration lineage check

CLEANUP-04 should include migration provenance, not only live SQL calls.

Add required audit step:

```bash
rg "heartbeat_watches|heartbeat_|watch_" alembic/versions
```

Document first-introduced migration, later ALTERs, and any incompatible schema transitions before rewriting LOBSTER-07/08/09.

### A6) Command portability fix

Replace Linux-only `md5sum` guidance in cleanup docs with macOS-safe command(s):

- `md5`
- or `shasum -a 256`

---

## Part B: Additional High-Confidence Loose Wires

### B1) Unwired SMS service

**File**: `app/services/sms_service.py`

Findings:

- No runtime imports outside tests/self.
- References non-existent config fields (`settings.twilio_*`) that are absent in `app/config.py`.

Action:

- Delete service + tests if Twilio is not planned this sprint.
- If Twilio is planned, rewire fully via router/tools and add config schema fields + env docs.

### B2) Orphaned Scout sheet formatter

**File**: `app/services/sheets_formatter.py`

Findings:

- No runtime imports outside tests.
- Explicitly Scout-oriented (`SCOUT_COLUMNS`, Scout sheet formatting) after Scout removal.

Action:

- Delete service + tests, or move under archived/legacy folder with clear deprecation note.

### B3) Unwired GA4 smart report helper

**File**: `app/services/ga4_query_helper.py`

Findings:

- No runtime imports outside tests.
- Substantial implementation that currently does not participate in production query path.

Action:

- Either wire into GA4 execution path intentionally, or delete/archive to reduce maintenance surface.

### B4) Duplicate/unused skill tool module

**File**: `app/mcp/tools/skill_tools.py`

Findings:

- Runtime skill handling is implemented through `app/mcp/tool_definitions.py` + `app/mcp/tool_router.py`.
- This module is only referenced by tests.

Action:

- Remove duplicate module and migrate tests to the runtime path, or refactor runtime to actually use this module (pick one source of truth).

### B5) Unwired ChatRequest fields

**File**: `app/routers/chat.py`

Findings:

- `include_drive` and `include_gmail` exist in `ChatRequest` but are not consumed in routing/orchestration.

Action:

- Either wire them into Light/Deep research tool selection or remove from request model to avoid API drift.

### B6) Google tool schema drift (fallback definitions)

**File**: `app/mcp/tool_definitions.py`

Findings:

- `get_google_cloud_tools()` tries to import `get_tool_definitions` from `google_cloud_client.py`, but that function is absent.
- Fallback tool names use stale naming (`gmail_search`, `drive_search`, `ga4_run_report`) that diverges from current naming conventions.

Action:

- Implement `get_tool_definitions()` in `google_cloud_client.py` OR remove the stale fallback and source definitions from the real MCP server/client path only.

### B7) Unused config keys (config drift)

**File**: `app/config.py`

Likely unused in current runtime:

- `moonshot_api_key`
- `programmable_search_engine`
- `google_api_key`
- `cohere_api_key`
- `anthropic_api_key`
- `enable_prompt_caching`
- `prompt_cache_ttl`

Action:

- Confirm no external dependency (scripts/deploy).
- Remove from settings model and `.env.example`, or mark as deprecated with explicit owner/timeline.

---

## Verification

1. `python -c "from app.main import app"` passes.
2. `pytest tests/ -x --tb=short` passes (or targeted subset with updated expectations).
3. `rg` checks for removed files return zero runtime references.
4. Admin prompt reload endpoint rejects unauthorized callers and logs authorized reloads.

---

## Files Expected to Change

- **Modified**: cleanup markdown docs (guardrail updates)
- **Potentially deleted/archived**:
  - `app/services/sms_service.py`
  - `app/services/sheets_formatter.py`
  - `app/services/ga4_query_helper.py`
  - `app/mcp/tools/skill_tools.py`
- **Potentially modified**:
  - `app/routers/chat.py`
  - `app/mcp/tool_definitions.py`
  - `app/config.py`
  - related tests/docs
