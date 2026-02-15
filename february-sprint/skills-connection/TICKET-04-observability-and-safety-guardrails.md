# TICKET-04: Observability and Safety Guardrails

**Priority**: Medium  
**Effort**: 60 minutes  
**Risk**: Low  
**Status**: Ready for Implementation  
**Depends on**: `TICKET-02-skills-v2-activation-for-ralph-browser-control.md`, `TICKET-03-browser-skill-selection-and-injection-hardening.md`

---

## Overview

Add clear observability around skill discovery and browser runtime selection, and verify safety boundaries remain intact after migration and activation.

---

## Problem

- Without structured logs, rollout issues are hard to diagnose.
- We need confidence that skill metadata does not accidentally broaden tool behavior.
- Startup and runtime should expose enough signal to debug missing-skill cases quickly.

---

## Required Changes

1. Startup logging (`app/main.py`):
   - total discovered skills
   - browser-agent skill count subset (if available)
2. Runtime logging (`browser_control` path):
   - V2 enabled/disabled mode
   - selected skill names
   - no-skill fallback event
3. Add safety checks that skill loading/selection failures are non-fatal.
4. Ensure logs do not include full raw skill bodies.

---

## Suggested Log Prefixes

- `[SKILLS][STARTUP]`
- `[SKILLS][SELECT]`
- `[BROWSER][SKILLS]`

---

## Acceptance Criteria

- [ ] Startup logs include discovered skills totals.
- [ ] Browser runs log selected skills and mode (legacy vs V2).
- [ ] Selection/load failures are visible in logs but do not crash browser task.
- [ ] No raw skill markdown bodies are emitted in logs.

---

## Validation Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/pytest tests -q
```

---

## Out of Scope

- Building new admin dashboards.
- Persisting skill-selection telemetry in DB.
