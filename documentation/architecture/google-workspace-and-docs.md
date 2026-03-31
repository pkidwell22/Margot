# Google Workspace And Docs

## Purpose

This document explains the active Google Workspace architecture and the current product intent around native Docs workflows.

## Canonical Files

### Connections And Runtime Selection

- `margot-backend/app/routers/google_cloud_connections.py`
- `margot-backend/app/services/google_cloud/runtime_selector.py`
- `margot-backend/app/services/google_cloud/runtime.py` — canonical runtime (DirectGoogleRuntime, protocol, MUTATING_TOOLS)
- `margot-backend/app/services/google_cloud/compat_runtime.py` — fallback/migration runtimes (SubprocessGoogleRuntime, ShadowGoogleRuntime)
- `margot-backend/app/services/google_cloud/credential_provider.py`
- `margot-backend/app/services/google_cloud/connection_manager.py`

### Tool Schemas (single source of truth)

- `margot-backend/app/services/google_cloud/tool_schemas.py`

### Direct Runtime Tool Handlers

- `margot-backend/app/services/google_cloud/marketing_tools.py`
- `margot-backend/app/services/google_cloud/productivity_tools.py`

### Tool Implementation Layer

- `margot-backend/app/services/google_cloud/tools/` — all Google tool classes (GCLR-005)
- `margot-backend/app/services/google_cloud/tools/docs_tools.py`
- `margot-backend/app/services/google_cloud/tools/report_style.py`
- `margot-backend/app/services/google_cloud/tools/workspace_helpers.py`

## Active Runtime Mode

- active default mode is backend-local direct runtime
- current mode is configured in `margot-backend/app/config.py`
- tool-to-connection routing contract is documented and enforced in `margot-backend/app/services/google_cloud/credential_provider.py` (see `TOOL_CONNECTION_TYPE` and the routing rules comment block above it)
- parity and prefix-rule tests in `tests/test_gdu2_connection_resolution.py` enforce the routing contract

## Connection Split

### Marketing Connection

- GA4
- Search Console
- Merchant Center
- PageSpeed

### Productivity Connection

- Gmail
- Drive
- Docs
- Slides
- Sheets
- Calendar

This split is active and should be preserved in tooling and documentation.

## Docs Product Intent

### Preferred Creation Path

- `docs_compose_report`

### Preferred Update Paths

- `docs_append_to_section`
- `docs_replace_section_by_heading`
- `docs_insert_section_after_heading`

### Verification Path

- `docs_qa_check`

### Fallback Only

- `docs_create_document`
- `docs_format_markdown`

The markdown-first path is fallback-only for raw markdown/text cases and should not be treated as the primary Docs authoring workflow.

## Important Invariants

- Docs, Slides, and Sheets outputs are preserved exactly by the context launderer
- exact preservation exists so the coordinator can safely plan structure-aware mutations
- browser automation should not be treated as the default path for Docs work
- API-first Workspace operations are the intended architecture

## Native Docs Capabilities Currently In Scope

- report composition
- section-aware updates
- tables
- images
- QA/readback verification
- Drive-based sharing permissions

## Compatibility / Fallback Surfaces

- `margot-backend/app/services/google_cloud/compat_runtime.py` — SubprocessGoogleRuntime and ShadowGoogleRuntime (GCLR-004)
- `margot-backend/app/services/google_cloud/shadow_comparator.py` — shadow-mode comparison telemetry (dormant)
- `margot-backend/app/mcp/google_cloud_client.py` — subprocess client (fallback transport)
- `margot-backend/app/mcp/google_cloud_mcp_server.py` — subprocess server (fallback target, imports schemas from `tool_schemas.py`)

These files are still wired as safety-net fallback infrastructure. They are not the preferred direction for new workflow design. No production code outside the fallback layer imports from `google_cloud_client.py` or `google_cloud_mcp_server.py` (GCLR-003).

## Operational Gotchas

- runtime mode changes are not something to casually treat as hot-swappable in-process
- auth failures should surface for reauth rather than silently falling back
- prompt/skill routing changes may require backend reload to fully take effect

## Documentation Rule For Future Google Work

Every new Workspace feature doc should explicitly state:

- which connection type it uses
- whether it mutates content, permissions, or metadata
- whether exact payload preservation matters afterward
- how it is verified
