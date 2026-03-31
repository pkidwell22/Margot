# Google Workspace Runbook

## Purpose

Operate and troubleshoot Google OAuth connections plus the active API-first Google Workspace and Docs workflow.

## Canonical Files

- `margot-backend/app/routers/google_cloud_connections.py`
- `margot-backend/app/services/google_cloud/credential_provider.py`
- `margot-backend/app/services/google_cloud/runtime.py` — canonical runtime
- `margot-backend/app/services/google_cloud/compat_runtime.py` — fallback/migration runtimes
- `margot-backend/app/services/google_cloud/runtime_selector.py`
- `margot-backend/app/services/google_cloud/tool_schemas.py` — single source of truth for tool definitions
- `margot-backend/app/services/google_cloud/marketing_tools.py`
- `margot-backend/app/services/google_cloud/productivity_tools.py`
- `margot-backend/app/services/google_cloud/tools/docs_tools.py`
- `margot-backend/skills/google-workspace-api/SKILL.md`
- `margot-backend/skills/google-docs-formatting/SKILL.md`

## Important Rules

- active runtime is backend-local direct mode
- Google routing is split between `marketing` and `productivity`
- Docs work should default to API-first native Docs tools
- `docs_compose_report` is preferred for structured report creation
- `docs_create_document` + `docs_format_markdown` is fallback only
- do not follow stale docs that use `default-user`

## Connection Types

### Marketing

- GA4
- Search Console
- Merchant Center
- PageSpeed

### Productivity

- Gmail
- Drive
- Docs
- Slides
- Sheets
- Calendar

## Core Endpoints

### List connections

```bash
curl "http://127.0.0.1:8000/api/google-cloud/connections?user_id=<USER_ID>"
```

### Get connection status summary

```bash
curl "http://127.0.0.1:8000/api/google-cloud/status?user_id=<USER_ID>"
```

### Get default connection

```bash
curl "http://127.0.0.1:8000/api/google-cloud/connections/default/<USER_ID>"
```

### Start OAuth flow

```bash
curl -X POST "http://127.0.0.1:8000/api/google-cloud/connections/oauth/start?user_id=<USER_ID>" \
  -H "Content-Type: application/json" \
  -d '{
    "connection_name":"My Productivity Connection",
    "connection_type":"productivity",
    "use_secondary_client":true
  }'
```

Important: the backend opens the browser and waits up to 120 seconds for callback completion.

### Cancel OAuth flow

```bash
curl -X POST "http://127.0.0.1:8000/api/google-cloud/connections/oauth/cancel?user_id=<USER_ID>" \
  -H "Content-Type: application/json" \
  -d '{"connection_type":"productivity","use_secondary_client":true}'
```

### Cancel slot-based productivity OAuth flow

```bash
curl -X POST "http://127.0.0.1:8000/api/google-cloud/connections/oauth/cancel-slot?user_id=<USER_ID>" \
  -H "Content-Type: application/json" \
  -d '{"slot":"work"}'
```

### Refresh one existing connection

```bash
curl -X POST "http://127.0.0.1:8000/api/google-cloud/connections/<CONNECTION_ID>/oauth/refresh?user_id=<USER_ID>"
```

### Set default connection

```bash
curl -X POST "http://127.0.0.1:8000/api/google-cloud/connections/<CONNECTION_ID>/set-default?user_id=<USER_ID>"
```

### Delete connection

```bash
curl -X DELETE "http://127.0.0.1:8000/api/google-cloud/connections/<CONNECTION_ID>?user_id=<USER_ID>"
```

## Docs Workflow Guidance

### Preferred report creation

- `docs_compose_report`

### Preferred section-aware updates

- `docs_append_to_section`
- `docs_replace_section_by_heading`
- `docs_insert_section_after_heading`

### Verification

- `docs_qa_check`

### Fallback only

- `docs_create_document`
- `docs_format_markdown`

## Common Checks

### No connection appears active

1. check `/api/google-cloud/status`
2. list all connections
3. re-run OAuth or refresh the specific connection

### Wrong Google account used for a tool

Check whether the tool should be routed to `marketing` or `productivity` and verify the active/default connection state.

### Docs output path seems odd

Check whether the workflow accidentally used markdown fallback instead of the native Docs path.

## Troubleshooting Checklist

1. verify backend is running
2. verify correct canonical `user_id`
3. check `/api/google-cloud/status`
4. list connections and inspect default/active state
5. if auth is stale, refresh or reconnect rather than assuming tool failure is unrelated
6. for Docs work, verify the native Docs tools were used instead of browser/markdown fallback paths

## Legacy Warning

- `margot-backend/OAUTH_SETUP_GUIDE.md` is legacy and not the system of record
- old MCP-oriented assumptions should not override the current direct-runtime architecture
