# GCLR-004 Isolate Compat Runtime Classes

## Status: Complete

## Goal

Separate compatibility/fallback runtime implementations from the canonical runtime module so that `runtime.py` contains only canonical code.

## Why

After GCLR-001 through GCLR-003, the canonical direct runtime was functionally separated from the compatibility surfaces. But `runtime.py` still contained all three runtime implementations in one file: `DirectGoogleRuntime` (canonical), `SubprocessGoogleRuntime` (fallback), and `ShadowGoogleRuntime` (dormant migration telemetry). This made it harder to identify at a glance which code is the canonical path versus compat infrastructure.

## Completed Work

### Extracted compat classes to `compat_runtime.py`

Created `app/services/google_cloud/compat_runtime.py` containing:
- `SubprocessGoogleRuntime` — subprocess fallback, wraps GoogleCloudMCPClient
- `ShadowGoogleRuntime` — dormant dual-run telemetry

`compat_runtime.py` imports from `runtime.py` (canonical → compat dependency direction is correct):
- `MUTATING_TOOLS` — used by ShadowGoogleRuntime to skip mutating tools
- `DirectGoogleRuntime` — referenced in ShadowGoogleRuntime constructor type
- `_strip_gcloud_prefix` — used by ShadowGoogleRuntime for tool name normalization

### Simplified `runtime.py`

`runtime.py` now contains only canonical code (159 lines, down from 282):
- `GoogleRuntimeMode` enum
- `GoogleToolRuntime` protocol
- `MUTATING_TOOLS` constant set
- `_strip_gcloud_prefix` helper
- `DirectGoogleRuntime` class

### Updated imports

- `runtime_selector.py` — imports compat classes from `compat_runtime` instead of `runtime`
- `test_google_runtime.py` — same import update

No other files needed changes. All other consumers import only canonical symbols (`DirectGoogleRuntime`, `MUTATING_TOOLS`) which remain in `runtime.py`.

### `shadow_comparator.py` unchanged

Already colocated in `app/services/google_cloud/` alongside `compat_runtime.py`. The name and location are clear. No move needed.

## Test Results

141 tests pass across 7 test files (1 pre-existing count drift failure in `test_gdu2_regression.py` unrelated to this work).

## Scope

- [x] SubprocessGoogleRuntime extracted from runtime.py to compat_runtime.py
- [x] ShadowGoogleRuntime extracted from runtime.py to compat_runtime.py
- [x] runtime.py contains only canonical code
- [x] Import updates in runtime_selector.py and test_google_runtime.py
- [x] No behavioral changes

## What Stayed Out of Scope

- Tool-class relocation (`app/mcp/tools/*.py` files) — GCLR-005
- Subprocess infrastructure removal — requires sustained zero-fallback-event period
- `shadow_comparator.py` relocation — already colocated, no benefit from moving
