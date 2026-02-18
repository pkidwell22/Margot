# CLEANUP-10: Google GenAI SDK Migration

**Priority**: P1  
**Estimated Time**: 1-3 days  
**Risk**: MEDIUM-HIGH — provider API migration

---

## Objective

Migrate deprecated `google.generativeai` usage to the supported `google.genai` SDK to prevent future breakage and maintain supportability.

---

## Scope

### 1) Inventory and migration mapping

- Identify all imports/usages of `google.generativeai` in backend runtime code.
- Current required migration target:
  - `app/services/image_service.py`
- Map each call path to equivalent `google.genai` API and keep behavior parity.

### 2) Update service implementations

- Migrate image generation paths to `google.genai`.
- Preserve current feature behavior (generation, options, error handling).
- Do not change request/response schemas for `/api/images/*` or chat Nano Banana flows.
- Explicit non-target in this ticket:
  - `app/services/video_service.py` (already on `google.genai`).

### 3) Update tests and mocks

- Rewrite mocks to new SDK surface.
- Keep existing behavioral assertions whenever possible.

### 4) Dependency cleanup

- Remove deprecated `google-generativeai` dependency from `requirements.txt` if no runtime code still imports it.
- Keep `google-genai` dependency and pin strategy aligned with current repo conventions.

### 5) Execution guardrails (no freestyle)

- No feature expansion in image/video products.
- No prompt, routing, or UI behavior changes unless required for SDK compatibility.
- No unrelated refactors bundled into this migration.

---

## Verification

```bash
cd margot-backend
./venv/bin/python -m pytest tests/test_image_service.py tests/test_image_api.py tests/test_image_upload_nanobana.py -q
./venv/bin/python -m pytest tests/test_chat_integration.py -q
./venv/bin/python -m pytest tests/ -q --tb=short --ignore=tests/e2e --ignore=tests/integration
```

Acceptance:

- No runtime import/use of deprecated `google.generativeai` in migrated paths.
- Image-related test suites pass.
- No functional regressions in API behavior for image endpoints.
- `google.generativeai` no longer appears in backend runtime imports.
- Deprecated SDK dependency is removed from `requirements.txt` when no longer needed.

---

## Out of Scope

- Feature expansion in image/video products
- Python runtime upgrade
