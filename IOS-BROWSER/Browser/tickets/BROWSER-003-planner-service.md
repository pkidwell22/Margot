# BROWSER-003: Planner Service

## Overview
Create a planner that converts user tasks into short, verifiable plans using skill guidance and explicit success criteria per step.

## Priority
P0 - Critical

## Effort
3-4 hours

## Dependencies
- BROWSER-001

---

## Requirements
1. Planner input: task string, optional current `BrowserState`, optional loaded skill content.
2. Planner output: `TaskPlan` with 3-10 steps and explicit success criteria per step.
3. Support structured JSON output validation with fallback parsing.
4. Enforce minimal planning rules:
   - Do not add unrequested steps.
   - If already on target page, skip navigation.
   - Use skills when a domain matches.
5. Add replan logic for blocking states (login wall, consent prompts, permission dialogs):
   - If executor detects a blocking state, it can request a replanned step list.
   - Steps added by replan must be marked as “required for success.”

## Implementation Notes
1. The planner should not execute actions. It only returns a plan.
2. Plans must include a `success_criteria` string per step.
3. Include a `required` flag per step for partial success handling.
4. Explicitly allow “required for success” steps even if not user-requested (login, consent, permission prompts).

## Success Criteria
1. Planner can produce a stable plan for a LinkedIn job search task.
2. Planner can produce a stable plan for a Google Drive spreadsheet update task.
