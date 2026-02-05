# BROWSER-019: Google Sheets Placeholder Resolution

## Overview
Extend recorded-flow placeholder resolution to support Google account selection and spreadsheet/tab targeting for Google Sheets deterministic flows.

## Priority
P1 - High

## Effort
1-2 hours

## Dependencies
- BROWSER-017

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

## Implementation Plan
1. Update `_resolve_placeholders` in `margot-backend/app/services/browser_control/ralph_loop.py` to include the new tokens.
2. Store defaults in `user_config.USER_PROFILE` or a Google-specific config object.
3. Add optional context override parsing in the BrowserAgent (task metadata or injected context).

## Testing
1. Run Google Sheets flow without overrides and verify defaults are used.
2. Run with overrides and confirm replacements occur.
3. Ensure LinkedIn placeholders still resolve as before.

## Success Criteria
1. Placeholders resolve correctly for Google Sheets flows.
2. Defaults work without additional configuration.
3. Overrides take precedence when provided.
