# TICKET-03: Browser Skill Selection and Injection Hardening

**Priority**: High  
**Effort**: 90 minutes  
**Risk**: Medium (selection quality and prompt context volume)  
**Status**: Ready for Implementation  
**Depends on**: `TICKET-01-move-february-browser-skills-into-backend-skills.md`, `TICKET-02-skills-v2-activation-for-ralph-browser-control.md`

---

## Overview

Harden browser skill selection so the moved skill pack is reliably considered and injected with predictable token usage and runtime behavior.

---

## Problem

- More browser skills increases selection complexity and token pressure.
- Poor selection/injection can cause irrelevant context or missed task-specific instructions.
- Browser path must remain stable as skill catalog grows.

---

## Required Changes

1. Validate browser selection pipeline uses:
   - `agent_type=browser`
   - current scoring weights and thresholds
   - token budget caps (`skill_inject_budget_tokens`, per-skill max)
2. Confirm only selected skill content is injected into Ralph loop prompt.
3. Add/adjust guardrails so failed skill selection does not fail browser run (fallback to no-skill execution).
4. Ensure domain change or repeated failures can trigger re-evaluation as currently designed.
5. Log selected skill names and total injected token estimate per run.

---

## Exact Files in Scope

- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/skills_selector.py`
- `margot-backend/app/services/skills/prompt_builder.py`
- `margot-backend/app/services/browser_control/ralph_loop.py`

---

## Acceptance Criteria

- [ ] Browser tasks with clear domain/task triggers select relevant moved skills.
- [ ] Injection stays within configured token budget.
- [ ] Skill selection failures degrade gracefully to execution without injected skills.
- [ ] Re-evaluation behavior remains functional after the expanded skill catalog move.

---

## Validation Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/python -c "from app.services.skills_selector import select_skills; from app.services.skills.types import AgentType; r=select_skills(task='apply to linkedin jobs with easy apply', url='https://www.linkedin.com/jobs/', agent_type=AgentType.BROWSER, include_content=False); print(r.skill_names)"
```

---

## Out of Scope

- New scoring algorithm design.
- UI changes for manual skill selection.
