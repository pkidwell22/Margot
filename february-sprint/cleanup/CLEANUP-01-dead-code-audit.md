# CLEANUP-01: Dead Code Audit & Removal

**Priority**: P0 — Run before CLEANUP-02  
**Estimated Time**: 1-2 hours  
**Risk**: LOW — all deletions are unreferenced files  
**Rollback**: `git checkout` on deleted files

---

## Objective

Remove dead code files that create confusion about which systems are active. Every file listed below has been verified as either unreferenced or superseded, but Claude Code MUST confirm each one via import tracing before deletion.

---

## Step 1: Delete Backup MCP Server Files

**Files to delete:**
- `app/mcp/google_cloud_mcp_server_backup_6tools.py`
- `app/mcp/google_cloud_mcp_server_expanded.py`

**Why**: These are standalone MCP servers (stdin/stdout JSON-RPC) that were superseded by the `google_cloud_client.py` MCP client architecture. Neither file is imported anywhere. The `_backup_6tools` variant has 6 tools; the `_expanded` variant has 37 tools. The live system uses the Google Cloud MCP client talking to an external MCP server process — these files are leftover iterations.

**Verification before deleting**: Run `grep -r "google_cloud_mcp_server_backup\|google_cloud_mcp_server_expanded" app/ --include="*.py"` and confirm zero hits (excluding the files themselves).

---

## Step 2: Audit `app/routers/research.py` (V1 Research Router)

**File**: `app/routers/research.py`

**Status**: NOT mounted in `main.py`. It imports from `app.services.deep_research.orchestrator` (the v1 orchestrator class). Since it's not in `main.py`'s router includes, its endpoints are unreachable.

**Action**: Delete `app/routers/research.py`.

**Verification**: Confirm it's not in `main.py`'s `app.include_router()` calls. (We already verified this — `main.py` mounts `specialized_research`, `light_research`, and `deep_research_v2`, but NOT `research`.)

---

## Step 3: Audit `app/services/deep_research/` (V1 Research Services)

**CAUTION**: This directory is PARTIALLY alive.

**Active files** (imported by `app/routers/specialized_research.py`):
- `specialized_orchestrator.py` — imported directly by the router
- `specialized_synthesis.py` — imported directly by the router
- `explorer.py` — imported by `specialized_orchestrator.py`
- `analyst.py` — imported by `specialized_orchestrator.py`
- `synthesizer.py` — imported by `specialized_orchestrator.py`
- `specialist.py` — imported by `specialized_orchestrator.py`

**Potentially dead files** (need verification):
- `orchestrator.py` — was used by the now-dead `research.py` router
- `subagent.py`
- `base_subagent.py`
- `citation.py`
- `config.py`
- `hybrid_sources.py`
- `knowledge_graph.py`
- `memory_integration.py`
- `model_client.py`
- `perspective.py`
- `synthesis.py`

**Action**: For each "potentially dead" file, run:
```bash
grep -r "from app.services.deep_research.<module_name>" app/ --include="*.py" | grep -v __pycache__
```

Also check for relative imports within the directory:
```bash
grep -r "from \.<module_name>\|from \.\.deep_research\.<module_name>" app/services/deep_research/ --include="*.py" | grep -v __pycache__
```

Delete any file with zero external or internal imports (other than from already-dead files). Leave files that are imported by the active specialized_* files.

---

## Step 4: Audit `app/services/light_research/` V1 Files

**Active files** (imported by the v2 orchestrator and router):
- `orchestrator_v2.py` — imported by `app/routers/light_research.py`
- `models_v2.py` — imported by the router and orchestrator_v2
- `research_agents_v2.py` — imported by orchestrator_v2
- `synthesis_v2.py` — imported by orchestrator_v2

**Potentially dead V1 files**:
- `orchestrator.py` (v1)
- `synthesis.py` (v1)
- `subagent.py`
- `base_subagent.py`
- `citation.py`
- `config.py`
- `explorer.py`
- `analyst.py`
- `specialist.py`
- `hybrid_sources.py`
- `knowledge_graph.py`
- `memory_integration.py`
- `model_client.py`
- `perspective.py`
- `synthesizer.py`

**Action**: Same import-tracing approach as Step 3. Verify each v1 file isn't imported by any v2 file before deleting.

---

## Step 5: Delete Orphaned Test File

**File**: `tests/test_coordinator_prompts.py`

**Why**: Tests the current `coordinator_prompts.py` which is being rewritten in CLEANUP-02. Delete the test file now; CLEANUP-02 will create new tests for the rewritten module.

**Verification**: Confirm the test file only tests `coordinator_prompts.py` and nothing else.

---

## Step 6: Audit Scattered `agents.md` Files

**Known locations** (7 copies):
- `app/agents.md`
- `app/mcp/agents.md`
- `app/models/agents.md`
- `app/routers/agents.md`
- `app/services/agents.md`
- `app/services/deep_research_v2/agents.md`
- `app/services/light_research/agents.md`
- `app/services/memory/agents.md`

**Action**: Do NOT delete these — they're likely Claude Code context files that help with in-directory work. But DO verify:
1. Are they all identical copies or different per-directory contexts?
2. If identical, note this for a future consolidation task.
3. If different, leave them as-is (they're serving a purpose).

Run: `md5 app/agents.md app/mcp/agents.md app/models/agents.md app/routers/agents.md app/services/agents.md app/services/deep_research_v2/agents.md app/services/light_research/agents.md app/services/memory/agents.md` (macOS) or `shasum -a 256 ...` (cross-platform)

Report findings but take no action.

---

## Step 7: Document Heartbeat/Watch System

The following files are **fully implemented production code** that was never documented in agents.md:

- `app/services/heartbeat_service.py` — Scheduled background check runner
- `app/services/watch_registry.py` (32KB) — Watch CRUD, evaluation, cooldown/hysteresis
- `app/services/watch_evaluators.py` — Evaluator classes for different watch types

**Action**: Do NOT modify these files. Instead, create a brief inventory document at `app/services/HEARTBEAT_INVENTORY.md` containing:
1. List of all functions/classes in each file with one-line descriptions
2. Database tables referenced (grep for table names in SQL queries)
3. Config flags that control the system (`heartbeat_enabled`, `heartbeat_user_id`, etc.)
4. Tools allowed during heartbeat runs (list from `HEARTBEAT_ALLOWED_TOOLS`)

This inventory is needed by LOBSTER-07/08/09 to understand what already exists before extending it.

---

## Verification

After all deletions:
1. Run `python -c "from app.main import app"` to verify no import errors
2. Run any existing tests: `pytest tests/ -x --tb=short`
3. Verify the server starts: `uvicorn app.main:app --host 0.0.0.0 --port 8000` (confirm no import errors in startup logs)

---

## Files Modified

- **Deleted** (after verification): backup MCP servers, dead research router, dead v1 research/light_research modules, orphaned test
- **Created**: `app/services/HEARTBEAT_INVENTORY.md`
- **NOT modified**: Any live production code
