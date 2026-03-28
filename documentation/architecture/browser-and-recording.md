# Browser And Recording

## Purpose

This document maps Margot's browser automation and Teach/recording architecture, including what is active, what is compatibility-only, and what operational conditions must be true for it to work reliably.

## Canonical Backend Files

### Tool Entry

- `margot-backend/app/mcp/tools/browser_control.py`
- `margot-backend/app/mcp/tools/browser_lite.py`

### Browser Automation Services

- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_control/orchestrator.py`
- `margot-backend/app/services/browser_control/ralph_loop.py`
- `margot-backend/app/services/browser_v2/agent.py`

### Recording Services

- `margot-backend/app/services/browser_control/recording_service.py`
- `margot-backend/app/services/browser_control/recording.py`
- `margot-backend/app/services/browser_control/recording_session.py`
- `margot-backend/app/services/browser_control/skills/recorded_flows.py`

### Routers

- `margot-backend/app/routers/browser.py`
- `margot-backend/app/routers/recording.py`
- `margot-backend/app/routers/flows.py`

## Active Automation Surfaces

### Agentic Browser Control

- `browser_control` is the main higher-level browser automation tool
- LinkedIn, Upwork, and Google Drive/Sheets tasks currently route into the Ralph runtime path
- generic site work routes into the newer BrowserAgentV2 path
- failures are normalized through `failure_taxonomy` if the selected agent does not return a canonical failure envelope itself

### Browser Lite

- low-level browser tools like navigation/click/snapshot/type live in `browser_lite.py`
- these are separate from full agentic orchestration

## Recording / Teach Flow

### API Surface

- `POST /api/recording/start`
- `POST /api/recording/stop`
- `POST /api/recording/save`
- `POST /api/recording/cancel`
- `GET /api/recording/status`

### Flow

1. client starts a recording session
2. backend connects to the browser and injects recorder listeners
3. actions are captured and normalized into steps/anchors/checkpoints
4. stop returns a reviewable flow payload
5. save writes canonical JSON flow files into the skill directory

## Recorded Flow Storage

### Canonical

- JSON-first storage in skill flow directories via `margot-backend/app/services/browser_control/skills/recorded_flows.py`

### Compatibility

- markdown fallback parsing from `SKILL.md` still exists for older flows

JSON-first flow storage is the preferred path.

## Desktop / Web UI Surfaces

- teach/recording orchestration in `margot-ui/src/App.tsx`
- API client in `margot-ui/src/services/recordingApi.ts`
- review/save UI in `margot-ui/src/components/skills/FlowPreviewModal.tsx`
- teach entry in `margot-ui/src/components/HeaderToolsMenu.tsx`

## Important Invariants

- browser automation requires a controllable Chrome/CDP target
- `/api/browser/*` routes are status/inspection oriented, not the main automation surface
- `stop` and `save` are distinct in the REST recording flow
- single-process assumptions still matter in parts of the recording session design

## Operational Gotchas

- Chrome must be launched with remote debugging on port `9222`
- unsupported contexts like `chrome://` or extension pages are not recordable in the normal way
- file chooser/modal state can block reliable recording
- navigation can invalidate injected recorder listeners and require re-arming
- route naming can be confusing: `flows.py` serves skill-scoped flow routes rather than a simple `/api/flows/*` surface

## Active vs Compatibility

### Active

- `browser_control` tool entry
- Ralph path for specialized browser tasks
- BrowserAgentV2 for more generic work
- REST recording flow
- JSON-first recorded flow storage

### Compatibility / Legacy

- chat-command style start/stop recording fallback inside `browser_control.py`
- markdown-only recorded flow parsing
- older single-flow assumptions preserved in some orchestration logic

## Product Guidance

- browser control is an active product surface
- however, normal chat sessions should not default to browser use when a direct/API path exists
- browser automation should be used when the task truly requires rendered-page interaction, user-flow execution, or recorded deterministic flows
