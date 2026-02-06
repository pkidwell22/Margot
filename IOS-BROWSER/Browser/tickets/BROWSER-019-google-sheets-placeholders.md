# BROWSER-019: Google Sheets Placeholder Resolution

## Overview
Extend recorded-flow placeholder resolution to support Google account selection and spreadsheet/tab targeting for Google Sheets deterministic flows.

## Priority
P1 - High

## Effort
2-3 hours

## Dependencies
- None

---

## Requirements
1. Add placeholder resolution for:
   - `{{google_account_email}}`
   - `{{sheet_name}}`
   - `{{sheet_tab}}`
2. Defaults:
   - `{{google_account_email}}` = `[REDACTED_EMAIL]`
   - `{{sheet_name}}` = `Gate Depot Reports`
   - `{{sheet_tab}}` = `February 2026`
3. Allow per-request overrides when provided in task context.
4. Apply placeholder resolution across relevant step fields (not only `value`):
   - `selector.text`, `selector.ariaLabel`, `selector.title`, `url`, and any string field used for matching/action.
5. Apply placeholder resolution for anchor matching text before comparison.
6. Separate identity defaults from workflow defaults:
   - `google_account_email` may live in `USER_PROFILE`.
   - `sheet_name`/`sheet_tab` should come from a domain/workflow defaults object or task context, not mixed into identity fields.

## Implementation Plan
1. Update `_resolve_placeholders` in `margot-backend/app/services/browser_control/ralph_loop.py` to include the new tokens.
2. Add a helper to recursively resolve placeholders in all string fields of a recorded step.
3. Resolve placeholders in anchors before `_should_run_recorded_flow` anchor checks.
4. Store defaults in a Google-specific defaults object and merge with per-request overrides.
5. Keep LinkedIn placeholder behavior unchanged.

## Testing
1. Run Google Sheets flow without overrides and verify defaults are used.
2. Run with overrides and confirm replacements occur.
3. Ensure LinkedIn placeholders still resolve as before.
4. Validate placeholders in `selector.text` and anchors are resolved correctly.

## Success Criteria
1. Placeholders resolve correctly for Google Sheets flows.
2. Defaults work without additional configuration.
3. Overrides take precedence when provided.
