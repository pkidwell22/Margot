# BROWSER-014: Recording Stability and Tab Attachment Fixes

## Overview
Fix browser recording reliability for LinkedIn by ensuring the recorder is injected only after the final document is stable, attached to the correct tab, and verified as active before the user begins the workflow.

## Priority
P1 - High

## Effort
2-3 hours

## Dependencies
- None

---

## Requirements
1. Make the page-stability check parse reliably.
   - Return JSON.stringify(...) from browser_evaluate in _wait_for_page_stable.
   - Parse JSON first; if parsing fails, fall back to raw content heuristics.
2. Gate injection on LinkedIn readiness.
   - Require either LinkedIn markers or a wait_for selector before start_recording.
   - Surface a user-facing status like "Waiting for LinkedIn to load..." when gating.
3. Deterministic tab attachment.
   - Capture tab list before and after window.open; select the newly created tab by diff.
   - If fallback to current tab, log the tab title and URL explicitly.
4. Recorder verification after injection.
   - Evaluate window.__margotRecorder?.active; if false, re-inject once.
   - If still inactive, return a clear error instead of "started".
5. Stop-recording tab scan uses the correct MCP tool names.
   - Replace browser_tabs usage with browser_tab_list/browser_tab_select if needed.
   - Optionally store the active tab URL/index on start and try it first on stop.

## Implementation Plan
1. Update _wait_for_page_stable in `margot-backend/app/services/browser_control/recording.py`:
   - Use `JSON.stringify({ url: window.location.href, readyState: document.readyState })`.
   - Add parsing fallback for raw string responses.
2. Add a LinkedIn readiness gate before start_recording:
   - Prefer `browser_wait_for` on a stable selector (jobs search input or scaffold layout).
   - Keep _wait_for_linkedin_ready as a secondary check.
3. Fix tab selection in open_new_tab_for_recording:
   - Get tab list before open, open new tab, get tab list after, and select the new index.
   - If diff fails, fall back to URL match and then current tab.
4. Add start_recording verification:
   - Evaluate recorder state immediately after injection.
   - If inactive, reinject once and then fail with a clear reason if still missing.
5. Normalize tab scan for stop_recording_any_tab:
   - Use browser_tab_list/browser_tab_select and handle missing tool gracefully.

## Testing
1. Start recording with no other LinkedIn tabs open.
2. Confirm logs show either "Page stable" or "LinkedIn markers detected" before "Recording started".
3. Perform 2-3 actions on LinkedIn and stop recording.
4. Verify "Recording saved" with non-zero steps.
5. Repeat with another LinkedIn tab open to validate correct tab targeting.

## Success Criteria
1. No "not_active" errors after a normal LinkedIn recording session.
2. Recorder is injected only after page stability or LinkedIn readiness is confirmed.
3. Tab attachment is deterministic; starting/stopping works even with multiple LinkedIn tabs open.
4. Failure paths are explicit (no false "Recording started" when recorder is inactive).
