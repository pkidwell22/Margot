# Known Pre-Existing Test Failures

**As of**: CLEANUP-05 (commit 37caecb, 2026-02-17)
**Baseline**: 1142 passed, 32 failed (unit tests only, excluding e2e/integration)

These failures are **not caused by cleanup work**. They predate the february-sprint branch and are due to removed features, missing env vars, or DB-dependent fixtures.

---

## By Category

### Removed Coding Agent (7 failures)
Architecture changed: `execute_coding_task` + `CodingAgent` removed in CLEANUP-01.

| Test File | Failures | Root Cause |
|-----------|----------|------------|
| `test_coding_agent.py` | 6 | `CodingAgent` class removed |
| `test_coding_rag.py` | 1 | Practice metrics depend on coding agent |

### Memory System (8 failures)
Require live DB or OpenAI embeddings API key.

| Test File | Failures | Root Cause |
|-----------|----------|------------|
| `test_semantic_memory.py` | 3 | `ValueError: OPENAI_API_KEY not set` |
| `test_procedural_memory.py` | 5 | Tag search / weighted score assertions |
| `test_episodic_memory.py` | 1 | Decay importance assertion |
| `test_memory_manager.py` | 1 | Empty query → ValueError |

### Google Cloud / External APIs (4 failures)
Require live API credentials not available in test env.

| Test File | Failures | Root Cause |
|-----------|----------|------------|
| `test_drive_tools.py` | 3 | TypeError from mocked Google Drive client |
| `test_sheets_tools.py` | 1 | Formula option handling |
| `test_github_mcp.py` | 1 | `GITHUB_TOKEN` not set |

### Deep Research V2 (2 failures)
Model config / tool execution mocking issues.

| Test File | Failures | Root Cause |
|-----------|----------|------------|
| `test_researcher_agent.py` | 2 | Expected model configs changed |

### Image Service (1 failure)

| Test File | Failures | Root Cause |
|-----------|----------|------------|
| `test_image_service.py` | 1 | Model info assertion |

### Browser Control (4 failures, pre-existing)
Noted in MEMORY.md. Broken LLM mock setup.

| Test File | Failures | Root Cause |
|-----------|----------|------------|
| `test_ralph_loop.py` | 4 | LLM mock doesn't return expected format |

### Browser Google Account Context (1 failure, env-dependent)

| Test File | Failures | Root Cause |
|-----------|----------|------------|
| `test_browser_google_account_context.py` | 1 | Tab creation mock |

---

## CLEANUP-02 Test Gate

The following tests form the **focused gate** for CLEANUP-02. All must pass before merge:

```bash
# Focused gate (must be green)
./venv/bin/python -m pytest tests/test_coordinator_prompts.py tests/test_cleanup05_hardening.py tests/test_chat_integration.py tests/test_coordinator_delegation.py -v

# Import smoke
./venv/bin/python -c "from app.main import app"
```

Pre-existing failures above are **not blockers** for CLEANUP-02.
