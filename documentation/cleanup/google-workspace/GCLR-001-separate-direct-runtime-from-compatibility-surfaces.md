# GCLR-001 Separate Direct Runtime From Compatibility Surfaces

## Status: Phase 1 Complete

## Goal

Make the backend-local direct Google runtime the unmistakable canonical path and isolate or retire nearby compatibility surfaces that still imply older MCP-centered ownership.

## Why

Google Workspace is one of the most important product areas. It already has a strong direct-runtime architecture, but older adjacency in `app/mcp/` and related files still creates confusion about which layer owns what. The canonical `tool_definitions.py` imported the `TOOLS` schema list from the subprocess MCP server, making the direct runtime appear dependent on compatibility infrastructure.

## Completed Work (Phase 1)

### Schema Extraction

- Created `app/services/google_cloud/tool_schemas.py` — single source of truth for all 108 Google tool definitions
- `tool_definitions.py` now imports from `tool_schemas.py` instead of `google_cloud_mcp_server.py`
- `google_cloud_mcp_server.py` now imports from `tool_schemas.py` (consumer, not source)
- Zero imports from `google_cloud_mcp_server` in the canonical `services/google_cloud/` layer

### Ownership Relabeling

- `runtime.py` header: clarifies DirectGoogleRuntime is canonical, subprocess/shadow are fallback/migration
- `runtime_selector.py` header: documents default is direct, fallback is safety-net, canary is dormant
- `shadow_comparator.py` header: marked as migration infrastructure, dormant under normal operation
- `google_cloud_client.py` header: marked as compatibility/fallback surface
- `google_cloud_mcp_server.py` header: marked as compatibility/fallback target
- `docs_tools.py`, `workspace_helpers.py` headers: marked as runtime-agnostic, shared by both paths
- `browser_control.py`: annotated subprocess client bypass with COMPAT comment

## Phase 2: Compat Class Isolation (addressed by GCLR-004)

~~Move `SubprocessGoogleRuntime` and `ShadowGoogleRuntime` from `runtime.py` into a compat-oriented module.~~ — done in GCLR-004, extracted to `compat_runtime.py` in same directory. `shadow_comparator.py` left in place (already colocated).

## Phase 3: Cross-Layer Bypass Removal (addressed by GCLR-003)

- ~~Fix `browser_control.py` to use `execute_with_fallback()` instead of direct subprocess client~~ — done in GCLR-003
- ~~Fix `pagespeed_tools.py` `load_credentials` import from MCP server~~ — done in GCLR-003

## Phase 4: Tool Class Relocation (addressed by GCLR-005)

- ~~Relocate `app/mcp/tools/{gmail,drive,sheets,calendar,docs,slides,pagespeed}_tools.py`, `workspace_helpers.py`, `report_style.py` to `app/services/google_cloud/tools/`~~ — done in GCLR-005
- Evaluate subprocess removal if fallback logs show zero events over sustained period

## Acceptance Criteria

- [x] Engineers can tell which file owns active behavior versus compatibility exposure
- [x] The direct runtime no longer looks secondary to older MCP-adjacent files
- [x] Canonical `services/google_cloud/` layer has zero imports from `google_cloud_mcp_server`
- [x] Follow-on deletions or relocations are identified for stale compatibility logic

## Guardrail

Do not break any remaining tool-definition or compatibility needs until those consumers are confirmed.
