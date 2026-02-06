# BROWSER-017: Google Sheets Teach Margot Skill

## Overview
Add a Google Sheets browser skill with deterministic recorded flows so Teach Margot can reliably choose the correct Google account, open the Gate Depot Reports spreadsheet, and select the February 2026 tab.

## Priority
P1 - High

## Effort
2-3 hours

## Dependencies
- BROWSER-018
- BROWSER-019
- BROWSER-020

---

## Requirements
1. Create a new skill file at `margot-backend/app/services/browser_control/skills/google_sheets.md`.
2. Include a "Deterministic Flows (Recorded)" block with flows:
   - `google_choose_account`
   - `sheets_open_file`
   - `sheets_select_tab`
3. Flows must use anchors and placeholders:
   - `{{google_account_email}}`
   - `{{sheet_name}}`
   - `{{sheet_tab}}`
4. Anchors must cover:
   - Google account chooser ("Choose an account", account email)
   - Google Sheets landing/search UI
   - Sheets tab bar for tab selection
5. The recorded steps should avoid generic selectors and prefer label/aria/visible text where possible.
6. Confirm skill discovery path for BrowserAgent:
   - Skills V2 path: ensure skill frontmatter/triggers/domains make it discoverable.
   - Legacy fallback path: either add Google Sheets matching or explicitly document "Skills V2 required".
7. Confirm recorded flow JSON parses via `parse_recorded_flows_from_text()`.

## Implementation Plan
1. Add `google_sheets.md` with skill overview, anchors, and the deterministic flow JSON block.
2. Use Teach Margot to record:
   - Account selection for `[REDACTED_EMAIL]`
   - Spreadsheet search/open for "Gate Depot Reports"
   - Tab selection for "February 2026"
3. Insert the recorded steps into the deterministic block.
4. Add short notes on placeholder usage and flow intent.
5. Verify the agent can actually load this skill during BrowserAgent task setup.
6. Add/confirm frontmatter fields needed for Skills V2 selection (`domains`, `url_patterns`, `triggers`, `agent_types`).

## Testing
1. Start Teach Margot recording on Google Sheets.
2. Verify the correct account is selected ([REDACTED_EMAIL]).
3. Open "Gate Depot Reports" and select "February 2026".
4. Replay via Browser Control and confirm the deterministic flows execute without LLM fallback.
5. Validate `google_sheets.md` recorded section parses with `parse_recorded_flows_from_text()`.
6. Validate the skill is discovered by skill registry/selector for a Google Sheets task.

## Success Criteria
1. Google Sheets flows load and run deterministically via anchors.
2. The correct account is selected without ambiguity.
3. The correct sheet and tab are opened consistently.
