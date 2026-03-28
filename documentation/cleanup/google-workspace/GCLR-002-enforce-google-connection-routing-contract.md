# GCLR-002 Enforce Google Connection Routing Contract

## Status: Complete

## Goal

Make the `marketing` vs `productivity` routing contract explicit, testable, and easier to maintain across all Workspace tools.

## Why

The split is product-critical and already established, but routing logic is important enough that it should be documented and enforced as an architectural contract rather than tribal knowledge.

## Completed Work

### Schema↔Routing Parity Test
- Added `TestSchemaRoutingParity.test_tool_schemas_parity` — enforces that every tool in `tool_schemas.py` has a `TOOL_CONNECTION_TYPE` entry (and vice versa)
- Prevents the most common drift scenario: adding a tool schema without a routing entry

### Prefix-Based Routing Rules Tests
- Added `TestPrefixRoutingRules` with 9 parametrized tests
- Enforces that all tools matching known prefixes (`gmail_*`, `drive_*`, `sheets_*`, `docs_*`, `slides_*`, `gcal_*` → productivity; `gsc_*`, `gmc_*`, `pagespeed_*` → marketing) map to the expected type
- Catches semantic errors like accidentally mapping a `gmail_*` tool to `marketing`

### Transitional Warning on Unmapped Fallback
- `credential_provider._resolve_connection()` now logs a warning when a tool is not in `TOOL_CONNECTION_TYPE`
- Labeled as transitional — parity tests are the real enforcement; the warning is a defensive guardrail

### Routing Contract Documentation
- Added routing rules comment block above `TOOL_CONNECTION_TYPE` in `credential_provider.py`
- Documents the routing rules, prefix conventions, and the 3-step process for adding a new tool

## Test Results

30 tests pass in `test_gdu2_connection_resolution.py`:
- 16 existing mapping correctness tests
- 1 parity test (schema ↔ routing)
- 9 prefix-rule tests
- 2 deduplication tests
- 1 runtime defaults test
- 1 is_default limitation test

## Current Routing Contract

| Category | Connection Type | Count |
|----------|----------------|-------|
| GA4 | marketing | 25 |
| GSC | marketing | 6 |
| GMC | marketing | 6 |
| PageSpeed | marketing | 2 |
| Summary helper | marketing | 1 |
| Gmail | productivity | 15 |
| Drive | productivity | 10 |
| Sheets | productivity | 12 |
| Docs | productivity | 16 |
| Slides | productivity | 3 |
| Calendar | productivity | 13 |
| **Total** | | **108** |

## Scope

- [x] Connection-type routing rules — documented and tested
- [x] Default connection selection behavior — fallback path now warns
- [ ] Slot-based productivity reconnect flows — unchanged, working correctly
- [ ] Failure/re-auth expectations when tokens are stale — unchanged, working correctly

## Acceptance Criteria

- [x] Routing rules are documented in one contract-focused location (`credential_provider.py`)
- [x] Tests clearly enforce tool-to-connection expectations (parity + prefix rules)
- [x] Engineers can debug wrong-account/wrong-connection issues with less guesswork (warning on unmapped fallback)
