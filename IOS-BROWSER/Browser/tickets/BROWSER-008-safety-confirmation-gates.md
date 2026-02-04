# BROWSER-008: Safety and Confirmation Gates

## Overview
Add explicit safety gates for sensitive actions such as login, posting, purchases, and irreversible edits.

## Priority
P1 - High

## Effort
1-2 hours

## Dependencies
- BROWSER-004
- BROWSER-005

---

## Requirements
1. Define a list of gated action types:
   - login submission
   - public posting
   - payments or checkout
   - destructive file operations
2. Executor must pause and request user confirmation before performing a gated action.
3. Define a concrete pause/resume protocol:
   - Executor returns `PendingConfirmation` with action metadata
   - UI/API responds with `Approved` or `Denied`
   - Executor resumes or aborts accordingly
4. Record the confirmation outcome in the trace log.

## Implementation Notes
1. A gate should be triggered by step metadata or detected page context.
2. Add a simple confirmation interface that can be wired to the UI later.
3. Include a timeout strategy so gates do not deadlock runs.

## Success Criteria
1. A gated action is blocked until confirmation is received.
2. The trace shows confirmation status and user choice.
