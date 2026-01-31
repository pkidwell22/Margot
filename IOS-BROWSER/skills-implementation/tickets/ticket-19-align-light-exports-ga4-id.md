# Ticket 19: Align Light Exports GA4 Property ID

## Priority: HIGH
## Status: READY
## Estimated Effort: 20-30 minutes

---

## Problem Statement

Light Exports GA4 property ID is inconsistent across the system:

- **prompts/coordinator.txt** uses `344682311`
- **skills/ga4-reporting/SKILL.md** uses `346108691`
- **skills/client-light-exports/SKILL.md** uses `346108691`
- **scripts/reset_oauth_connections.py** references `346108691`

This causes contradictory guidance between the system prompt and skill injection.

---

## Implementation

### 1) Choose Source of Truth

Decide the correct Light Exports GA4 property ID (either `344682311` or `346108691`).

### 2) Update All References

**Files to update (make all match the chosen ID):**

- `margot-backend/prompts/coordinator.txt`
- `margot-backend/skills/ga4-reporting/SKILL.md`
- `margot-backend/skills/client-light-exports/SKILL.md`
- `margot-backend/scripts/reset_oauth_connections.py`

### 3) Optional: Add a Consistency Note

If desired, add a short note in `ga4-reporting/SKILL.md` indicating the canonical Light Exports ID to reduce future drift.

---

## Verification

1) Ensure only one Light Exports GA4 ID exists:
```
rg "344682311|346108691" margot-backend
```
Expected: only the chosen ID appears.

2) Run a GA4 query for Light Exports and verify the property ID in logs/tool call.

---

## Rollback

Revert to the previous IDs if the change causes incorrect GA4 data retrieval.

---

## Notes

- The system prompt and skills must agree or the coordinator may call conflicting properties.
