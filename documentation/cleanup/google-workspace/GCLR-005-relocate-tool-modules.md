# GCLR-005 Relocate Google Tool Modules to Canonical Layer

## Status: Complete

> Historical note: this ticket predates BAR-005. The browser tool inventory
> listed below reflects the branch state at GCLR-005 completion, not the current
> browser runtime.

## Goal

Move Google tool implementation modules from `app/mcp/tools/` to `app/services/google_cloud/tools/` so the canonical runtime layer owns the code it executes.

## Why

GCLR-001 through GCLR-004 established `app/services/google_cloud/` as the canonical Google runtime layer — schemas, runtime selector, credential provider, and compat classes all live there. But the concrete tool implementations (`GmailTools`, `DriveTools`, `DocsTools`, etc.) still lived under `app/mcp/tools/`, creating an ownership mismatch.

## Completed Work

### Files Moved (9)

From `app/mcp/tools/` to `app/services/google_cloud/tools/`:

- `workspace_helpers.py` — shared utility (standalone)
- `report_style.py` — report styling contract (standalone)
- `gmail_tools.py` — GmailTools class
- `drive_tools.py` — DriveTools class
- `sheets_tools.py` — SheetsTools class
- `calendar_tools.py` — CalendarTools class
- `docs_tools.py` — DocsTools class
- `slides_tools.py` — SlidesTools class
- `pagespeed_tools.py` — PageSpeedTools class

### Import Updates

- `app/services/google_cloud/productivity_tools.py` — 7 imports updated to new location
- `app/mcp/google_cloud_mcp_server.py` — 7 imports updated to new location
- 3 internal cross-imports (docs→helpers, docs→report_style, sheets→helpers, slides→helpers)
- 15 test files — all import paths and `@patch()` string targets updated

### Files Staying in `app/mcp/tools/`

At ticket completion time, the remaining non-Google tools included
`browser_control.py`, `browser_lite.py`, `mac_control.py`, `applescript.py`,
`__init__.py`. Current branch state differs: `browser_lite.py` has been removed.

## Test Results

### Google tool suite (V5)

553 collected, 531 passed, 4 failed (pre-existing), 18 skipped/deselected.

The 4 failures are in `tests/integration/test_gmail_integration.py` — `TypeError: object dict can't be used in 'await' expression`. Root cause: fixture uses `Mock()` for async connection manager methods that are `await`ed. **Confirmed pre-existing**: identical failures reproduce on the pre-GCLR-005 codebase (`git stash` baseline). Not caused by tool relocation.

### Runtime regression suite (V6)

108 collected, 107 passed, 1 failed (pre-existing).

The 1 failure is `test_gdu2_regression.py::TestMappingCompleteness::test_productivity_count` — stale assertion expects 69, actual is 70. Pre-existing branch debt from GCLR-002.

### Pre-existing failures (not caused by GCLR-005)

| Test | Root Cause | Pre-existing? |
|------|-----------|---------------|
| `test_gmail_integration::test_gmail_search_with_connection` | `Mock()` not `AsyncMock()` for awaited method | Yes — verified against baseline |
| `test_gmail_integration::test_gmail_with_default_connection` | Same | Yes |
| `test_gmail_integration::test_drive_with_productivity_connection` | Same | Yes |
| `test_gmail_integration::test_sheets_with_productivity_connection` | Same | Yes |
| `test_gdu2_regression::test_productivity_count` | Stale count assertion (69 vs 70) | Yes |

## Scope

- [x] 9 files moved to `app/services/google_cloud/tools/`
- [x] All production and test imports updated
- [x] Subprocess MCP server imports updated and verified
- [x] Zero remaining old-path references in `app/` and `tests/`
- [x] No behavioral changes

## What Stayed Out of Scope

- Non-Google tools in `app/mcp/tools/` — not part of Google runtime layer
- Subprocess infrastructure removal — requires sustained zero-fallback-event period
- Historical ticket docs (`claude_tickets/`) — document what was true at time of writing
