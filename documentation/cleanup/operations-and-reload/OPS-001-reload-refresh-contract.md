# OPS-001 Reload And Refresh Contract

## Goal

Make reload and refresh behavior explicit and simpler across prompts, skills, task executor startup, and other startup-time registrations.

## Why

One of the biggest sources of wasted time is not knowing whether a change needs a file save, API refresh, backend restart, or a full clean dev-session reset.

## Scope

- prompt reload behavior
- skills refresh behavior
- generated skills refresh behavior
- task executor startup assumptions
- any import-time or startup-time cached behavior that routinely surprises engineers

## Candidate Files

- `margot-backend/app/routers/admin.py`
- `margot-backend/app/services/coordinator_prompts.py`
- `margot-backend/app/services/skills_manager.py`
- `margot-backend/app/main.py`
- `margot-backend/run_dev.py`

## Deliverables

- clear reload matrix by subsystem
- code cleanup opportunities where explicit refresh can replace restart-only behavior
- updated runbooks reflecting the final contract

## Acceptance Criteria

- engineers can tell what kind of reload is required for common changes
- unnecessary restart-only behavior is reduced where practical
- startup-time side effects are easier to discover and debug
