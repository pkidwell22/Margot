# BROWSER-015: Tab List Parsing and Index Alignment

## Overview
Fix remaining tab selection ambiguity by normalizing Playwright tab list parsing, aligning selection indices with the same source list, and using a real before/after diff to identify the newly opened tab.

## Priority
P1 - High

## Effort
1-2 hours

## Dependencies
- BROWSER-014

---

## Requirements
1. Parse `browser_tab_list` and `browser_tabs` responses into a normalized list.
   - Support JSON content strings and structured dict responses.
   - Preserve `index`, `id`/`targetId`, `title`, and `url` when present.
2. Ensure tab selection uses indices from the same source list.
   - Do not mix CDP ordering with Playwright index selection.
   - Only use CDP as a fallback for URL hints, not for index selection.
3. Replace the "new tab is last" heuristic with a real diff.
   - Prefer `id`/`targetId` diff; fall back to URL+title.
4. Improve selection observability.
   - Log source tool name and selected tab metadata (index/title/url).

## Implementation Plan
1. Update `_get_tab_list` in `margot-backend/app/services/browser_control/recording.py`:
   - Attempt `browser_tab_list` first, parse `result["content"]` if needed.
   - If unavailable, attempt `browser_tabs` and parse similarly.
   - Use CDP only if both MCP tools fail, returning URL/title without index.
2. Update `_select_tab_by_index` to accept a `source` enum (playwright_tabs, browser_tabs), and only use indices from lists built by that source.
3. Update `_find_new_tab_index`:
   - Compare before/after lists using `id`/`targetId` when available.
   - If no IDs, compare URL+title tuple.
4. Update `open_new_tab_for_recording`:
   - Use the same list source for diff and selection.
   - If the diff fails, fall back to URL match on that same source list.

## Testing
1. Start recording with two existing LinkedIn tabs open.
2. Confirm the newly opened tab is selected (log shows expected title and URL).
3. Stop recording and verify steps are captured (not_active does not occur).

## Success Criteria
1. New tab selection is deterministic and aligns with the tab list source.
2. No reliance on "last tab" heuristics.
3. Recording start/stop works with multiple LinkedIn tabs open.
