# Ticket 28: AppleScript Destructive Guardrails

## Priority: P1 High
## Status: READY
## Estimated Effort: 20-30 minutes

---

## Problem Statement

The AppleScript safety filter does **not** currently block all operations flagged as destructive in the skills. For example, `sleep` and `log out` are not in `DESTRUCTIVE_PATTERNS`, so they can execute without confirmation.

---

## Implementation

**File:** `margot-backend/app/mcp/tools/applescript.py`

Expand `DESTRUCTIVE_PATTERNS` to include:

- `\bsleep\b`
- `\blog\s+out\b`
- `\bmove\s+.*\s+to\s+trash\b` (optional, if you want explicit confirmation for trash)

Consider adding a short comment explaining why these are considered destructive.

---

## Verification

1) Run a sleep script and confirm it blocks with `requires_confirmation: true`.
2) Run a log out script and confirm it blocks.
3) (Optional) Run a Finder “move to trash” script and confirm it blocks if enabled.

---

## Rollback

Revert the added patterns from `DESTRUCTIVE_PATTERNS`.
