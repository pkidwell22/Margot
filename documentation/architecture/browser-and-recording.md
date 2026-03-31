# Browser And Recording

## Purpose

This document maps Margot's browser automation and recording architecture
after the BAR-005 cleanup (Ides of March sprint) and the follow-on Browser Use
stabilization work. The old Ralph agent, BrowserAgentV2, Playwright MCP client,
and Browser Lite tools have been removed. Browser execution now routes through
`BrowserUseAgent` backed by the Browser Use library.

## Canonical Backend Files

### Tool Entry

- `margot-backend/app/mcp/tools/browser_control.py` — Coordinator-facing tool, dispatches to BrowserUseAgent

### Browser Execution

- `margot-backend/app/services/browser/agent.py` — BrowserUseAgent wrapper
- `margot-backend/app/services/browser/config.py` — Browser Use + OpenRouter LLM config
- `margot-backend/app/services/browser/__init__.py`

### Surviving Infrastructure (browser_control/)

- `margot-backend/app/services/browser_control/connection.py` — Chrome CDP connection utilities
- `margot-backend/app/services/browser_control/failure_taxonomy.py` — Canonical failure codes (LOBSTER2-004)
- `margot-backend/app/services/browser_control/trace_collector.py` — Trace artifact persistence (LOBSTER2-005)
- `margot-backend/app/services/browser_control/user_config.py` — User profile placeholders still used by recording routes

### Recording Services (present but intentionally non-functional after BAR-005)

- `margot-backend/app/services/browser_control/recording_service.py`
- `margot-backend/app/services/browser_control/recording.py`
- `margot-backend/app/services/browser_control/recording_session.py`
- `margot-backend/app/services/browser_control/skills/recorded_flows.py`
- `margot-backend/app/services/browser_control/teach_telemetry.py`

> **Recording status (BAR-005):** Recording endpoints remain present and
> routable but are intentionally non-functional. The recording service depends
> on `get_playwright_client` from the deleted `playwright_client.py`. Calls to
> recording endpoints will error at invocation time, not at server startup.
> Reconnecting recording on top of Browser Use is a separate follow-up ticket.

### Routers

- `margot-backend/app/routers/browser.py` — CDP status/tabs endpoints
- `margot-backend/app/routers/recording.py` — Recording REST endpoints (non-functional)
- `margot-backend/app/routers/flows.py` — Skill-scoped flow routes

## Active Execution Path

```
Coordinator
  → browser_control tool (app/mcp/tools/browser_control.py)
    → BrowserUseAgent (app/services/browser/agent.py)
      → Browser Use library
        → Chrome via cdp_url (canonical)
        → Chrome via system_chrome (fallback)
```

- BrowserUseAgent wraps the Browser Use `Agent` class with Margot-specific config
- LLM calls route through OpenRouter (OpenAI-compatible endpoint)
- Skills inject domain knowledge via `extend_system_message`
- Failures classify through `failure_taxonomy.py` into canonical codes
- Connection management uses `connection.py` (CDP on port 9222)
- `cdp_url` is the canonical connection strategy and expects `margot-chrome` or equivalent Chrome launch with remote debugging enabled
- `system_chrome` exists as a config fallback but is not the preferred operational path
- `browser_control` now returns a structured envelope plus compact `llm_context_raw` so browser evidence stays in tool traces/telemetry instead of being appended to the final assistant message

## Skill Injection

- Skills are selected by `skills_selector.py` using `AgentType.BROWSER` thresholds
- Partitioned into inject/available/ignored tiers by score and token budget
- Injected skills append to the Browser Use system prompt via `extend_system_message`
- Skill content lives in `skills/` SKILL.md files (65 skills, shared across agents)

## Recorded Flow Storage

### Canonical

- JSON-first storage in skill flow directories via `recorded_flows.py`

### Compatibility

- Markdown fallback parsing from `SKILL.md` still exists for older flows

JSON-first flow storage is the preferred path.

## Desktop / Web UI Surfaces

- teach/recording orchestration in `margot-ui/src/App.tsx`
- browser-mode message send/display shaping in `margot-ui/src/hooks/useChat.ts`
- API client in `margot-ui/src/services/recordingApi.ts`
- review/save UI in `margot-ui/src/components/skills/FlowPreviewModal.tsx`
- teach entry in `margot-ui/src/components/HeaderToolsMenu.tsx`

## Important Invariants

- Browser automation requires a controllable Chrome/CDP target on port 9222
- `/api/browser/*` routes are status/inspection oriented, not the main automation surface
- `stop` and `save` are distinct in the REST recording flow
- Single-process assumptions still matter in parts of the recording session design
- the `[BROWSER CONTROL MODE]` prefix is still the routing trigger, but the backend/frontend strip it from persisted and displayed user message text

## Operational Gotchas

- Chrome must be launched with remote debugging on port 9222 (`margot-chrome` alias)
- the practical preferred launch shape is a dedicated profile, for example `--remote-debugging-port=9222 --user-data-dir="$HOME/.margot-chrome"`
- Unsupported contexts like `chrome://` or extension pages are not automatable
- Browser Use manages its own Playwright instance via CDP — do not start a separate Playwright server

## What Was Removed in BAR-005

| Component | Files | Reason |
|-----------|-------|--------|
| Ralph agent | `browser_control/agent.py`, `ralph_loop.py`, `orchestrator.py`, `prompts.py`, `verification.py`, `loop_detector.py`, `fallbacks.py`, `visual_click.py`, `checkpoint_verifier.py`, `screenshot_utils.py`, `cover_letter.py`, `tools.py`, `file_handler.py` | Replaced by BrowserUseAgent |
| Upwork adapter | `browser_control/upwork_adapter.py` | Depended on deleted Playwright MCP client |
| BrowserAgentV2 | `browser_v2/` (entire directory) | Replaced by BrowserUseAgent |
| Playwright MCP client | `mcp/playwright_client.py` | Browser Use manages Playwright directly |
| Browser Lite tools | `mcp/tools/browser_lite.py` | No longer needed |
| Old skill files | `browser_control/skills/registry.py`, `*.md` skill files | Superseded by V2 skills in `skills/` |

## Product Guidance

- Browser control is an active product surface
- Normal chat sessions should not default to browser use when a direct/API path exists
- Browser automation should be used when the task truly requires rendered-page interaction
