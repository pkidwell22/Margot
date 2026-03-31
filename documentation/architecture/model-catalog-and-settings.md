# Model Catalog And Settings

## Purpose

This document maps the model catalog subsystem: how LLM provider profiles are defined, resolved, and exposed to clients, including thinking-level gating, web search provider selection, and runtime resilience.

## Canonical Backend Files

### Router

- `margot-backend/app/routers/models.py` — catalog API endpoints

### Catalog Core

- `margot-backend/app/services/models/catalog.py` — `ModelCatalog` (singleton): O(1) profile resolution, runtime config building
- `margot-backend/app/services/models/profiles.py` — hardcoded `PROFILES` dict defining all supported models
- `margot-backend/app/services/models/types.py` — `ModelProfile` (immutable dataclass), `CoordinatorRuntimeConfig`, provider/tier/capability enums

### Presentation

- `margot-backend/app/services/models/presentation.py` — converts profiles to API response shapes with computed badges, warnings, and recommendations

### Resilience

- `margot-backend/app/services/models/resilience.py` — `classify_coordinator_error()`, `stream_with_resilience()`: error taxonomy, retry, and fallback logic

## Active Flow

1. backend startup: `ModelCatalog` singleton loads all `PROFILES` into memory
2. client fetches catalog: `GET /api/models/coordinator` returns model list with display metadata
3. user selects model in UI; selection stored in localStorage (web) or AppSettings (iOS)
4. chat request includes `selected_model_id`
5. `ModelCatalog.resolve(model_id)` → `ModelProfile` (O(1) lookup)
6. `ModelCatalog.build_runtime_config(model_id, reasoning_enabled, reasoning_level)` → `CoordinatorRuntimeConfig`
7. streaming wrapped by `stream_with_resilience()`:
   - retry: 1 retry on transient errors (timeout, network, server error) before first real chunk
   - fallback: to catalog default on model-attributable failures (disabled in Phase 1)

## ModelProfile Fields

Each profile is an immutable dataclass with:

- identity: `model_id`, `display_name`, `provider`, `family`, `tier`
- capability flags: `supports_streaming`, `supports_tool_calls`, `supports_parallel_tool_calls`, `supports_structured_output`, `supports_reasoning_toggle`, `supports_reasoning_levels`, `supports_stream_usage`, `supports_prompt_caching`
- quality: `tool_call_reliability`, `json_reliability`, `latency_class`, `cost_class`
- reasoning: `reasoning_mode`, `reasoning_required`

All profiles are hardcoded in `profiles.py`. Catalog changes require code update + deployment — there is no database or config-file override.

## Supported Providers

### Certified (production-proven)

- `x-ai/grok-4.1-fast` — default, full capabilities, fast
- `anthropic/claude-sonnet-4.6` — certified (17/18)
- `google/gemini-3.1-pro-preview-customtools` — certified (17/18), requires reasoning

### Fallback-Assisted

- `openai/gpt-5.4` — 15/18 certification
- `z-ai/glm-5` — 16/18 certification
- `minimax/minimax-m2.5`, `minimax/minimax-m2.7` — low cost
- `moonshotai/kimi-k2.5` — 18/18 but slow
- `xiaomi/mimo-v2-pro`, `xiaomi/mimo-v2-omni` — low cost, untested

## Thinking Levels And Reasoning

### Supported Levels

`none`, `default`, `minimal`, `low`, `medium`, `high`, `xhigh`

### Gating

- UI only shows thinking-level picker when `profile.supports_reasoning_levels == True`
- requesting a level on a non-supporting model silently degrades to `default`
- `reasoning_mode` field maps to provider-specific parameters (e.g., OpenRouter's `reasoning.effort`)
- `reasoning_required` flag means the model always uses reasoning; level selection adjusts depth

## Web Search Providers

Hardcoded options: `firecrawl` (search + page fetching) and `brave` (search only).

Stored in `localStorage['margot_selected_web_provider']` (default: `brave`). Selection surfaces in `WebProviderPicker.tsx`.

## API Surface

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/api/models/coordinator` | list all models (optional `include_experimental`, `platform` filters) |
| GET | `/api/models/coordinator/{model_id}` | full model detail with capabilities and runtime policy |

### Response Shape

```json
{
  "default_model": "x-ai/grok-4.1-fast",
  "recommended_model": "x-ai/grok-4.1-fast",
  "catalog_version": "3.0.0",
  "models": [...]
}
```

Each model entry includes computed `badges` (Certified, Reasoning), `warnings` (Experimental, scheduled-task-disabled), and `recommended_for` tags.

## Resilience

`stream_with_resilience()` wraps coordinator streaming:

- **retry**: 1 retry on transient errors (timeout, network, server 5xx) — only before first real content chunk
- **fallback**: to catalog default model on model-attributable failures — infrastructure exists but **disabled in Phase 1** (`allow_fallbacks=False`)
- **stream commitment**: once the first real chunk (content, tool call, or finish_reason) is emitted, no retry or fallback occurs
- future phases will enable `safe` and `aggressive` fallback modes

### Default Model Fallback Chain

1. `coordinator_default_model` setting (new)
2. `coordinator_model` setting (legacy)
3. `RuntimeError` at catalog initialization if both fail

## Client Surfaces

### Desktop / Web

- `margot-ui/src/components/ModelPicker.tsx` — model selection dropdown; fetches via `fetchCoordinatorModels()`, session-cached; shows badges, warnings; experimental selection requires confirmation
- `margot-ui/src/components/ThinkingLevelPicker.tsx` — reasoning level selector; model-aware, hidden when not supported
- `margot-ui/src/components/WebProviderPicker.tsx` — web search provider toggle (firecrawl / brave)
- `margot-ui/src/components/ConfigurationPage.tsx` — configuration management (env keys, connections, settings)

### iOS

- `IOS-APP/Margot/Services/ModelCatalogService.swift` — observable service, fetches once per session, shared as environment object
- `IOS-APP/Margot/Services/ModelCatalogClient.swift` — HTTP client for catalog fetch
- `IOS-APP/Margot/Views/AdvancedSettingsView.swift` — model picker, reasoning toggle, parameter sliders (temperature, max tokens)
- experimental models gated by `AppSettings.showExperimentalModels`

## Important Invariants

- all model profiles are hardcoded in `profiles.py` — no database or runtime config override
- catalog is read-only at runtime; adding/changing models requires code change + deployment
- model selection persists client-side only (localStorage / AppSettings); backend resolves on each request
- `supports_reasoning_levels` gates the UI; `reasoning_required` gates the backend behavior

## Gotchas

- if both `coordinator_default_model` and `coordinator_model` settings are empty or point to unknown models, catalog init fails with `RuntimeError`
- experimental models are hidden by default in client UIs; users must explicitly toggle to see them
- fallback infrastructure exists but is disabled — a model failure currently surfaces as an error, not a transparent fallback
- resilience retry window is narrow: only before first real content chunk; mid-stream errors are terminal
- certification scores (e.g., 17/18) are manually maintained in profiles, not auto-tested

## Active vs Compatibility

### Active

- `margot-backend/app/services/models/catalog.py`
- `margot-backend/app/services/models/profiles.py`
- `margot-backend/app/services/models/types.py`
- `margot-backend/app/services/models/presentation.py`
- `margot-backend/app/services/models/resilience.py`
- `margot-backend/app/routers/models.py`

### Compatibility

- `coordinator_model` config key (legacy, superseded by `coordinator_default_model` but still used as fallback)
