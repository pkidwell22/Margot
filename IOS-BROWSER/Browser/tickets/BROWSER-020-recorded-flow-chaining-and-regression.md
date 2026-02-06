# BROWSER-020: Recorded Flow Chaining and Regression Matrix

## Overview
Define and implement how multiple deterministic flows execute in sequence for one task (e.g., Google Sheets: choose account -> open spreadsheet -> select tab), and add a regression matrix to prevent LinkedIn regressions.

## Priority
P1 - High

## Effort
3-4 hours

## Dependencies
- BROWSER-018

---

## Requirements
1. Support running multiple recorded flows in one browser task.
2. Define execution model explicitly:
   - Preferred: orchestrator-level flow chain mapped to LoopTasks.
   - Alternative: in-loop queue with explicit phase transitions.
3. Provide deterministic transition rules between flows (success/failure/skip).
4. Preserve LLM fallback at each stage when a flow does not match anchors.
5. Add a shared regression checklist covering LinkedIn + Google Sheets.

## Implementation Plan
1. Add flow chain metadata in skill content (order + optional prerequisites).
2. Update orchestrator/agent wiring to run flow chain stages in order.
3. On stage failure:
   - Attempt LLM fallback for the same stage.
   - If still failing, stop chain based on failure mode (fail-fast vs continue).
4. Add structured logs for chain stage start/finish/fallback.
5. Add regression matrix documentation and test checklist.

## Regression Matrix
1. LinkedIn Easy Apply with recorded flow enabled.
2. LinkedIn with recorded flow intentionally disabled (LLM fallback path).
3. Google Sheets with full chain (account -> sheet -> tab).
4. Google Sheets with anchor mismatch (LLM fallback path).

## Testing
1. Execute Google Sheets chain end-to-end and verify stage progression.
2. Force one stage mismatch and verify fallback behavior.
3. Re-run LinkedIn scenarios and confirm no behavior regressions.

## Success Criteria
1. Multi-stage deterministic flows execute in defined order.
2. Each stage has reliable fallback and clear logs.
3. LinkedIn behavior remains stable.
