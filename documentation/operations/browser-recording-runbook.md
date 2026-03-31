# Browser Recording Runbook

> **Status (BAR-005):** Recording endpoints are present but intentionally
> non-functional after BAR-005. The recording service depends on
> `get_playwright_client` from the deleted `playwright_client.py`. Calls
> to recording endpoints will error at invocation time. Reconnecting
> recording on top of Browser Use is a separate follow-up ticket.
>
> The procedural content below is retained for future replatforming reference.

## Purpose

Operate, verify, and troubleshoot browser automation readiness. Recording
content is retained here only as future replatforming reference because the
recording endpoints are intentionally non-functional right now.

## Canonical Files

- `margot-backend/app/routers/browser.py`
- `margot-backend/app/routers/recording.py`
- `margot-backend/app/routers/flows.py`
- `margot-backend/app/services/browser/agent.py`
- `margot-backend/app/services/browser/config.py`
- `margot-backend/app/services/browser_control/connection.py`
- `margot-backend/app/services/browser_control/recording_service.py`
- `margot-backend/app/services/browser_control/recording.py`
- `margot-backend/app/services/browser_control/skills/recorded_flows.py`
- `margot-ui/src/services/recordingApi.ts`
- `margot-ui/src/components/skills/FlowPreviewModal.tsx`

## Preconditions

- backend must be running
- for active browser automation, Chrome should be launched with remote debugging enabled on port `9222`
- use a normal scriptable web page, not `chrome://`, extensions, or other unscriptable contexts

## Start Chrome For Browser Control

```bash
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222 --user-data-dir="$HOME/.margot-chrome"
```

Optional shell alias suggested by the backend:

```bash
alias margot-chrome='/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222 --user-data-dir="$HOME/.margot-chrome"'
```

Notes:

- this `cdp_url` path is the canonical browser connection strategy
- Browser Use also supports `system_chrome` as a config fallback, but that is not the preferred operational path

## Readiness Checks

### Browser connection status

```bash
curl "http://127.0.0.1:8000/api/browser/status"
```

### Open tabs

```bash
curl "http://127.0.0.1:8000/api/browser/tabs"
```

Important: `/api/browser/*` is a readiness/status surface, not the main automation execution surface.

## Recording Flow

The commands below document the route shapes and request contracts, but they
are expected to fail at call time until recording is replatformed on top of
Browser Use.

### Start recording

```bash
curl -X POST "http://127.0.0.1:8000/api/recording/start" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "<USER_ID>",
    "flow_name": "example_flow",
    "skill_name": "",
    "target_url": "https://example.com"
  }'
```

### Check recording status

```bash
curl "http://127.0.0.1:8000/api/recording/status"
```

### Stop recording

```bash
curl -X POST "http://127.0.0.1:8000/api/recording/stop?user_id=<USER_ID>"
```

Important: stop returns built steps/events, but does not save the flow.

### Save recording

```bash
curl -X POST "http://127.0.0.1:8000/api/recording/save" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "<USER_ID>",
    "session_id": "<SESSION_ID>",
    "steps": [],
    "anchors": [],
    "scope": "page"
  }'
```

### Cancel recording

```bash
curl -X POST "http://127.0.0.1:8000/api/recording/cancel?user_id=<USER_ID>"
```

## Recorded Flow Management

- recorded flows are stored JSON-first in skill directories
- markdown fallback parsing still exists for older flows
- skill-scoped flow management routes are served from `margot-backend/app/routers/flows.py`

Example route shapes:

- `GET /api/skills/{skill_name}/flows`
- `POST /api/skills/{skill_name}/flows/{flow_name}/rollback`

## Important Runtime Rules

- REST recording flow was the preferred operational path before BAR-005 and remains the intended future shape after recording is replatformed
- chat-command style recording still exists for compatibility, but should not be the default workflow
- chat-command recording auto-saves on `stop`; the REST flow requires explicit `stop` and then `save`
- single-process assumptions still matter in parts of recording session handling
- all browser tasks now route through BrowserUseAgent (Browser Use library)

## Common Failure Modes

### Browser not connected

- Chrome was not launched with CDP port `9222`
- wrong browser instance is open

### Recording endpoint errors immediately

- expected current behavior after BAR-005
- recording service still imports a stubbed `get_playwright_client` and raises when invoked
- browser automation can still work normally even though teach/recording does not

### Recording starts but captures nothing useful

- page is unscriptable
- modal/file chooser blocked the recorder
- navigation wiped recorder listeners and the page needs re-arming

### Stop worked but no flow appears later

- expected if `save` was never called
- REST flow separates stop from save

### Flow behavior differs from recording expectation

- anchors/scope/order/priority may affect runtime selection
- older flows may carry compatibility assumptions
- manual selector edits in review UI can drift from the structured shape execution expects

## Troubleshooting Checklist

1. verify `/api/browser/status` first
2. verify you are using a scriptable target page
3. if debugging browser automation, verify the active connection strategy is still `cdp_url` unless you intentionally switched to `system_chrome`
4. do not expect `/api/recording/*` to succeed until recording is replatformed
5. inspect skill flow files if the runtime is not selecting the saved flow you expected
6. remember that browser use is for true rendered-page tasks, not the default path when a direct/API workflow exists
