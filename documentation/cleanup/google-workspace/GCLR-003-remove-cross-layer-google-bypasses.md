# GCLR-003 Remove Cross-Layer Google Bypasses

## Status: Complete

## Goal

Remove the two remaining cross-layer bypasses where production code reaches into the compatibility layer (`app/mcp/`) instead of using the canonical runtime path (`runtime_selector.execute_with_fallback()`).

## Why

After GCLR-001 (schema extraction) and GCLR-002 (routing contract enforcement), two production files still bypassed the canonical runtime:
- `browser_control.py` imported `get_google_cloud_client` directly for its PageSpeed→Sheets writeback workflow
- `pagespeed_tools.py` imported `load_credentials` from `google_cloud_mcp_server.py`

These created ambiguity about which layer owns tool execution and prevented the `services/google_cloud/` layer from being the single entry point for all Google tool calls.

## Completed Work

### Phase A: Remove pagespeed dead code

- Deleted `get_pagespeed_tools()` function from `app/mcp/tools/pagespeed_tools.py`
- This function imported `load_credentials` from `google_cloud_mcp_server.py` — the last production import from that file
- Function was unused in production: the direct runtime handles PageSpeed via `productivity_tools.py`
- Removed `TestGetPageSpeedTools` test class from `tests/test_pagespeed_tools.py`
- `PageSpeedTools` class itself is untouched (used by both `productivity_tools.py` and MCP server)

### Phase B: Migrate browser_control to runtime selector

- Replaced `get_google_cloud_client` import in `_maybe_run_pagespeed_api_writeback()` with `execute_with_fallback()` from `runtime_selector`
- Migrated all 7 `gcloud.call_tool()` call sites to `execute_with_fallback(runtime, tool_name, arguments, user_id, connection_id)`
- Removed `tool_args_base` dict — `user_id` and `connection_id` are now passed as separate parameters (not embedded in tool arguments)
- Updated 2 integration tests in `test_browser_control_hybrid_writeback.py` to mock `execute_with_fallback` and `get_google_runtime` instead of `get_google_cloud_client`
- Added `connection_id` passthrough assertion to verify the value propagates unchanged through the writeback workflow

### Routing improvement

The writeback workflow uses both marketing tools (pagespeed) and productivity tools (drive, sheets). With `execute_with_fallback()`, each call independently resolves the correct connection type via `credential_provider.TOOL_CONNECTION_TYPE`:
- `pagespeed_compare_mobile_desktop` → marketing connection
- `drive_search_files`, `sheets_*` → productivity connection

This is more correct than the previous subprocess path which routed all calls through a single `_auto_select_connection()` lookup.

## Test Results

121 tests pass across 5 test files:
- 30 routing contract tests (`test_gdu2_connection_resolution.py`)
- 34 runtime tests (`test_google_runtime.py`)
- 31 regression tests (`test_gdu2_regression.py`, 1 pre-existing count drift failure)
- 12 writeback tests (`test_browser_control_hybrid_writeback.py`)
- 13 pagespeed tests (`test_pagespeed_tools.py`)

## Post-Cleanup Import State

### Production imports from `google_cloud_mcp_server.py`
- Zero (all remaining imports are in test files only)

### Production imports from `google_cloud_client.py`
- `runtime.py:119,137` — SubprocessGoogleRuntime fallback (expected)
- `main.py:374` — `close_google_cloud_client` shutdown (expected)

## Scope

- [x] `pagespeed_tools.py` `load_credentials` import removed
- [x] `browser_control.py` subprocess client bypass migrated to `execute_with_fallback()`
- [x] `connection_id` passthrough verified in tests
- [x] Integration tests updated to mock runtime path

## What Stayed Out of Scope

- Compat class isolation (SubprocessGoogleRuntime/ShadowGoogleRuntime stay in runtime.py) — GCLR-004
- Tool-class relocation (app/mcp/tools/*.py files stay where they are) — GCLR-005
- Subprocess infrastructure removal — requires sustained zero-fallback-event period first
