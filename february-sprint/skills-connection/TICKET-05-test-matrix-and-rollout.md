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

---

## Rollout Plan

1. Ship code/tests with `enable_skills_v2` code default unchanged (`false`).
2. Enable in staging via environment variable.
3. Validate logs and test scenarios with moved skills.
4. Enable in production via environment variable.
5. Monitor first 24-48 hours for selection misses and fallback rates.

---

## Acceptance Criteria

- [ ] Automated tests added/updated for discovery, mode gating, and selection behavior.
- [ ] Staging rollout checklist completed with evidence.
- [ ] Production activation steps documented and repeatable.
- [ ] Rollback plan documented (`enable_skills_v2=false`).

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
