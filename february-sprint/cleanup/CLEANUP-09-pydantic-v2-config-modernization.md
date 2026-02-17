# CLEANUP-09: Pydantic V2 Config Modernization

**Priority**: P1  
**Estimated Time**: 0.5-1.5 days  
**Risk**: MEDIUM — broad model touchpoints

---

## Objective

Migrate deprecated class-based Pydantic `Config` usage to Pydantic V2 style (`ConfigDict`) to remove deprecation debt and reduce upgrade risk.

---

## Scope

### 1) Replace class-based config patterns

- Replace `class Config:` usage with `model_config = ConfigDict(...)` in the following files only:
  - `app/models/conversation.py`
  - `app/models/coding_practice.py`
  - `app/models/google_cloud.py`
  - `app/services/deep_research_v2/knowledge_sources/base.py`
- Preserve current behavior while migrating:
  - `from_attributes = True` -> `ConfigDict(from_attributes=True)`
  - `extra = "allow"` -> `ConfigDict(extra="allow")`

### 2) Preserve API behavior

- Ensure serialization aliases and validation behavior remain unchanged.
- Keep response contract stable for existing clients.
- Do not rename fields, change defaults, or alter enum serialization behavior.

### 3) Targeted test validation

- Prioritize model-heavy routes and schemas (conversations, coding_practice, google_cloud models, etc.).

### 4) Execution guardrails (no freestyle)

- No schema redesign or model hierarchy refactors.
- No non-Pydantic cleanup bundled into this ticket.
- Keep edits constrained to Pydantic config migration only.

---

## Verification

```bash
cd margot-backend
./venv/bin/python -m pytest tests/test_conversation_service.py tests/test_coding_rag.py tests/test_chat_integration.py -q
./venv/bin/python -m pytest tests/ -q --tb=short --ignore=tests/e2e --ignore=tests/integration
```

Acceptance:

- Pydantic deprecation warnings from touched models are eliminated.
- No schema contract regressions in tested endpoints.
- `class Config:` no longer exists in the four target files listed in Scope.

---

## Out of Scope

- Reworking model architecture
- Runtime/Python version upgrades
- Google SDK migration
