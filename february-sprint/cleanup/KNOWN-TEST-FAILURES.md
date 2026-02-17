# Known Pre-Existing Test Failures

**As of**: CLEANUP-09 (2026-02-17)
**Baseline**: 1092 passed, 0 failed, 1 skipped (unit tests only, excluding e2e/integration)

All 26 pre-existing failures have been resolved by TEST-DEBT-01.

---

## Resolution Summary

| Category | Tests Fixed | Fix Type |
|----------|------------|----------|
| Coding Agent (`test_coding_agent.py`) | 6 | Stale expectations: tool count 5→11, sandbox mock, timeout assertion |
| Coding RAG (`test_coding_rag.py`) | 1 | DB isolation: unique user_id + practice title |
| Memory System (procedural, semantic, episodic, manager) | 10 | Production bug fix (empty-query guard) + DB isolation (unique user_ids) |
| Drive Tools (`test_drive_tools.py`) | 3 | Mock hardening: reset_mock + Path.is_dir isolation |
| Sheets Tools (`test_sheets_tools.py`) | 1 | Mock hardening: reset_mock before invocation |
| GitHub MCP (`test_github_mcp.py`) | 1 | Env skip: `skipif not GITHUB_TOKEN` |
| Deep Research V2 (`test_researcher_agent.py`) | 2 | Stale expectations: model config + enriched result fields |
| Image Service (`test_image_service.py`) | 1 | Stale expectation: model name update |
| Browser (`test_browser_google_account_context.py`) | 2 | Dispatcher mock for account chooser + CDP mode fix |

### Production Bug Fixes (2 files)
- `app/services/memory/semantic.py`: Empty-query guard in `retrieve()` — returns `[]` early
- `app/services/memory/memory_manager.py`: Empty-query guard in `get_context()` — skips retrieval layers

### Skipped Tests (1)
- `test_github_mcp.py::test_github_connection` — skipped when `GITHUB_TOKEN` not set (requires live GitHub connection)

---

## Known Warnings Baseline

After CLEANUP-10, the following non-actionable warnings remain in the test suite (4 total):

| Warning | Source | Addressed By |
|---------|--------|--------------|
| `PendingDeprecationWarning: Please use import python_multipart` | `starlette/formparsers.py` | Starlette upgrade (external) |
| `FutureWarning: non-supported Python version (3.9.6)` | `google/api_core` | CLEANUP-11 (Python 3.11) |
| `NotOpenSSLWarning: urllib3 v2 only supports OpenSSL 1.1.1+` | `urllib3` | CLEANUP-11 (Python 3.11) |
| `PydanticDeprecatedSince212: @model_validator(mode='after') on classmethod` | `google/genai/types.py` | External SDK fix (track under CLEANUP-10 follow-up) |

### Warnings Eliminated by CLEANUP-10
- `FutureWarning: google.generativeai package deprecated` from `app/services/image_service.py` — migrated service to `google.genai` and removed `google-generativeai` dependency.

### Warnings Eliminated by CLEANUP-09
- `PydanticDeprecatedSince20: class-based config` ×4 from `conversation.py`, `coding_practice.py`, `google_cloud.py`, `base.py` — replaced `class Config:` with `model_config = ConfigDict(...)` (4 instances → 0)

### Warnings Eliminated by CLEANUP-08
- `DeprecationWarning` from `regex=` parameter in `conversations.py` (2 instances → 0)
- `RuntimeWarning: coroutine 'Connection._cancel'` from `test_chat_integration.py` (`test_memory_stats`, `test_semantic_memories_endpoint`) (2 instances -> 0)

---

## Verification

```bash
cd ~/Projects/Margot/margot/margot-backend

# Import smoke
./venv/bin/python -c "from app.main import app; print('import ok')"

# Full unit test suite (must be 0 failures)
./venv/bin/python -m pytest tests/ --tb=short --ignore=tests/e2e --ignore=tests/integration -q
```
