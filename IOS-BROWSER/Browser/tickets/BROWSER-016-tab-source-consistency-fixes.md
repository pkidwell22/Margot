# BROWSER-016: Tab Source Consistency Fixes

## Overview
Close the remaining tab-selection gaps by preventing CDP ordering from being used for Playwright index selection, handling source changes during before/after diffing, and restoring non-JSON tab parsing fallbacks.

## Priority
P1 - High

## Effort
1-2 hours

## Dependencies
- BROWSER-015

---

## Requirements
1. Do not use CDP ordering for Playwright tab selection.
   - If the tab list source is CDP, avoid index-based selection.
   - Use CDP only for URL hints and logging.
2. Handle source changes between before/after tab lists.
   - If the list source changes, re-fetch using the same tool if possible.
   - If not possible, skip index diffing and fall back to URL/title matching only.
3. Restore non-JSON tab parsing fallback.
   - If `content` is non-JSON text, extract URLs via regex to build a basic list.
4. Improve logging around fallback paths.
   - Log when CDP is used for hints only.
   - Log when source mismatch forces URL-only fallback.

## Implementation Plan
1. Update `_parse_tabs_from_response` in `margot-backend/app/services/browser_control/recording.py`:
   - Add a regex fallback to extract URLs from raw text content.
   - Build minimal tab entries (`url`, `title` if present).
2. Update `_select_tab_by_index`:
   - If `source == TabSource.CDP`, return False with a clear log.
   - Avoid attempting `browser_tab_select`/`browser_tabs` in CDP mode.
3. Update `open_new_tab_for_recording`:
   - If source changes between before/after, attempt a re-fetch with the original source tool.
   - If still mismatched, skip `_find_new_tab_index` and fall back to `_select_tab_by_url` only.
4. Update `_select_tab_by_url` to ignore CDP entries for index selection.
   - Use CDP list only as URL hints; do not select by index when CDP is the source.

## Testing
1. Start recording with two LinkedIn tabs already open.
2. Confirm logs show source consistency and URL-only fallback if needed.
3. Verify newly opened tab is selected and recording captures steps.

## Success Criteria
1. No index-based selection when tab source is CDP.
2. Source mismatches do not produce incorrect "new tab" detection.
3. Recording starts/stops correctly with multiple LinkedIn tabs open.
