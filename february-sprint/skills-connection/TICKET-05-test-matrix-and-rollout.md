# TICKET-05: Test Matrix and Rollout

**Priority**: High  
**Effort**: 120 minutes  
**Risk**: Medium (environment behavior and backward compatibility)  
**Status**: Ready for Implementation  
**Depends on**: `TICKET-01-move-february-browser-skills-into-backend-skills.md`, `TICKET-02-skills-v2-activation-for-ralph-browser-control.md`, `TICKET-03-browser-skill-selection-and-injection-hardening.md`, `TICKET-04-observability-and-safety-guardrails.md`

---

## Overview

Build a focused test matrix and execute staged rollout for browser-skill integration without regressing legacy browser-control behavior.

---

## Required Tests

1. **Discovery/validation test**
   - Backend `skills/` includes moved browser skills and validates successfully.
2. **Legacy mode test**
   - `enable_skills_v2=false` keeps existing browser behavior intact.
3. **V2 mode test**
   - `enable_skills_v2=true` selects/injects browser skills for matching tasks.
4. **No-match fallback test**
   - Tasks with no strong skill match run successfully without injected skills.
5. **Token budget test**
   - Expanded skill catalog still respects injection token budget.
6. **Regression check for LinkedIn + Google Sheets workflows**
   - Core browser paths still complete or fail with expected controlled errors.

Prefer adding/updating tests in existing suites first:

- `margot-backend/tests/test_skills_manager.py`
- `margot-backend/tests/test_skills_selector.py`
- `margot-backend/tests/test_browser_planner_v2.py`
- `margot-backend/tests/integration/test_skills_integration.py`

---

## Rollout Plan

1. Ship code/tests with `enable_skills_v2` code default unchanged (`false`).
2. Enable in staging via environment variable.
3. Validate logs and test scenarios with moved skills.
4. Enable in production via environment variable.
5. Monitor first 24-48 hours for selection misses and fallback rates.

---

## Staging Checklist (Evidence Required)

- [ ] `ENABLE_SKILLS_V2=true` set in staging environment.
- [ ] Backend startup log confirms skills loaded from canonical backend `skills/`.
- [ ] At least 3 browser tasks executed (LinkedIn, Google task, generic web task).
- [ ] Each run captured selected-skill log lines.
- [ ] Any no-skill fallbacks reviewed and accepted.

---

## Acceptance Criteria

- [ ] Automated tests added/updated for discovery, mode gating, and selection behavior.
- [ ] Staging rollout checklist completed with evidence.
- [ ] Production activation steps documented and repeatable.
- [ ] Rollback plan documented (`enable_skills_v2=false`).
- [ ] Post-rollout smoke verifies legacy-off and V2-on scenarios in non-prod.

---

## Validation Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/pytest tests -q
```

---

## Rollback

- Set `ENABLE_SKILLS_V2=false` in environment and restart backend.
- Browser-control path returns to legacy loading behavior.

---

## Coding-Agent Tripwires

1. Do not mark rollout complete without log evidence from staging.
2. Do not skip regression checks for LinkedIn and Google browser flows.
3. Do not remove rollback instructions during cleanup.
