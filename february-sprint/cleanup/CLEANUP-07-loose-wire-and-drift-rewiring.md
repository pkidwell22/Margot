# CLEANUP-07: Loose-Wire and Drift Rewiring

**Priority**: P0 — Run after CLEANUP-06, before LOBSTER-01  
**Estimated Time**: 2-4 hours  
**Risk**: MEDIUM — touches request routing and tool schema assembly

---

## Objective

Fix high-impact "loose wire" and drift issues where API contracts, tool definitions, or settings imply behavior that is not actually wired at runtime.

This ticket is rewiring-focused (not broad deletion) and should leave the codebase with one clear source of truth per behavior.

---

## Scope

### 1) Chat request contract drift

**File**: `app/routers/chat.py`

Current drift:

- `include_drive` and `include_gmail` are present on `ChatRequest` but not consumed.
- Light research path currently sets `connection_id=None` instead of using `request.connection_id`.

Action:

- Wire `request.connection_id` into Light Research orchestrator initialization.
- Either:
  - implement `include_drive` / `include_gmail` in research tool-selection path, or
  - remove these fields from `ChatRequest` and API docs.

Decision rule:

- If behavior can be implemented safely in this ticket, wire it.
- If not, remove misleading request fields now and open a focused feature ticket to reintroduce later.

### 2) Google tool definition source drift

**Files**:

- `app/mcp/tool_definitions.py`
- `app/mcp/google_cloud_client.py`

Current drift:

- `tool_definitions.py` attempts `from app.mcp.google_cloud_client import get_tool_definitions`, but that function does not exist.
- Fallback tool names are stale and risk divergence from runtime router names.

Action:

- Choose one source of truth for Google tool schemas and enforce it:
  - Option A: implement `get_tool_definitions()` in `google_cloud_client.py` and use it everywhere.
  - Option B: remove stale fallback path and source definitions directly from active MCP server/client schema output.

Acceptance requirement:

- Tool names returned by schema builder must match dispatchable runtime names.

### 3) Duplicate skill tool implementation drift

**Files**:

- `app/mcp/tools/skill_tools.py`
- `app/mcp/tool_definitions.py`
- `app/mcp/tool_router.py`

Current drift:

- Runtime skill dispatch and schema definitions are in `tool_router.py` and `tool_definitions.py`.
- `app/mcp/tools/skill_tools.py` is a parallel implementation and appears test-only.

Action:

- Keep only one runtime source of truth.
- Update tests to validate the active runtime path, not duplicate modules.

### 4) Config key drift cleanup (non-destructive)

**File**: `app/config.py`

Likely stale keys:

- `moonshot_api_key`
- `programmable_search_engine`
- `google_api_key`
- `cohere_api_key`
- `anthropic_api_key`
- `enable_prompt_caching`
- `prompt_cache_ttl`

Action:

- Confirm usage across `app/`, `tests/`, and `scripts/`.
- For unused keys, either:
  - remove from settings and env examples, or
  - mark as deprecated with a clear owner and sunset date.

---

## Procedure

1. Baseline current behavior with targeted checks:
   - request model field usage
   - tool schema names vs dispatch names
   - config key usage map
2. Implement rewiring/refactors above with tests adjusted to runtime truth.
3. Remove or deprecate drifted fields/keys/docs.
4. Verify import/startup/tests.

---

## Verification

1. `python -c "from app.main import app"` passes.
2. `pytest tests/ -x --tb=short` passes.
3. Chat request behavior aligns with declared fields (no unused API flags).
4. Google tool schema builder returns only runtime-dispatchable names.
5. Skill tool tests target the actual runtime path (no duplicate-path dependency).

---

## Out of Scope

- Dead code deletions already covered by CLEANUP-01 and CLEANUP-06.
- Large-scale `chat.py` decomposition (CLEANUP-03).
