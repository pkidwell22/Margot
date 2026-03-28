# Browser Recording Runbook

## Purpose

Operate, verify, and troubleshoot browser automation readiness and Teach/recording flows.

## Canonical Files

- `margot-backend/app/routers/browser.py`
- `margot-backend/app/routers/recording.py`
- `margot-backend/app/routers/flows.py`
- `margot-backend/app/services/browser_control/connection.py`
- `margot-backend/app/services/browser_control/recording_service.py`
- `margot-backend/app/services/browser_control/recording.py`
- `margot-backend/app/services/browser_control/skills/recorded_flows.py`
- `margot-ui/src/services/recordingApi.ts`
- `margot-ui/src/components/skills/FlowPreviewModal.tsx`

## Preconditions

- backend must be running
- Chrome must be launched with remote debugging enabled on port `9222`
- use a normal scriptable web page, not `chrome://`, extensions, or other unscriptable contexts

## Start Chrome For Browser Control

```bash
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222
```

Optional shell alias suggested by the backend:

```bash
alias margot-chrome='/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222'
```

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

- REST recording flow is the preferred operational path
- chat-command style recording still exists for compatibility, but should not be the default workflow
- chat-command recording auto-saves on `stop`; the REST flow requires explicit `stop` and then `save`
- single-process assumptions still matter in parts of recording session handling
- specialized site work may route differently from generic BrowserAgentV2 work

## Common Failure Modes

### Browser not connected

- Chrome was not launched with CDP port `9222`
- wrong browser instance is open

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
3. confirm recording started and status reflects an active session
4. confirm you called `stop` and then `save`
5. inspect skill flow files if the runtime is not selecting the saved flow you expected
6. remember that browser use is for true rendered-page tasks, not the default path when a direct/API workflow exists
