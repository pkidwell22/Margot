# TICKET-02: Skills V2 Activation for Ralph Browser Control

**Priority**: High  
**Effort**: 90 minutes  
**Risk**: Medium (runtime behavior switch behind feature flag)  
**Status**: Ready for Implementation  
**Depends on**: `TICKET-01-move-february-browser-skills-into-backend-skills.md`

---

## Overview

Ensure Ralph browser-control execution path uses Skills V2 selection/injection when enabled, while preserving legacy behavior when disabled.

---

## Problem

- Ralph path still defaults to legacy skill loading unless `enable_skills_v2=true`.
- Sprint browser skills only become useful at runtime when V2 path is active.
- Activation needs to be explicit and safe for staged rollout.

---

## Required Changes

1. Verify and harden `enable_skills_v2` gate behavior in:
   - `margot-backend/app/services/browser_control/agent.py`
2. Ensure V2 initialization path actually feeds selected skill context into Ralph loop prompt (`LoopConfig.skill_context`).
3. Keep legacy fallback path unchanged when flag is off.
4. Keep code default in `app/config.py` as:
   - `enable_skills_v2: bool = False`
5. Add/update deployment docs to specify env-based activation for staging/production.

---

## Exact Integration Points (Do Not Improvise)

- `BrowserAgent._load_skill_for_task(...)`
  - V2 path when flag is enabled.
  - Legacy keyword path when flag is disabled.
- `BrowserAgent.initialize_for_task(...)`
  - Must preserve existing fallback behavior when V2 is disabled.
- `BrowserAgent.run(...)`
  - Ensure selected skill context is still passed to Ralph orchestrator/loop.
- `app/config.py`
  - Keep `enable_skills_v2` default false.

Optional hardening during this ticket:
- `app/services/browser_control/skills/registry.py`
  - Avoid relying on import-time `_ENABLE_SKILLS_V2` snapshots in tests; read `settings.enable_skills_v2` at call time.

---

## Implementation Notes

- Use backend `skills/` directory as canonical source.
- Do not require code-default flip to activate in environments.
- Add explicit logging at browser run start to show whether V2 or legacy skill path is being used.
- Do not change BrowserAgentV2 behavior in this ticket.

---

## Acceptance Criteria

- [ ] With `enable_skills_v2=false`, Ralph path uses legacy loading exactly as before.
- [ ] With `enable_skills_v2=true`, Ralph path uses Skills V2 selection and injects context.
- [ ] Selected skill context includes moved browser skills when task relevance matches.
- [ ] Activation is controllable only via env/config change (no code edit needed per environment).
- [ ] Startup/runtime logs make mode selection explicit (`legacy` vs `v2`).

---

## Required Tests

1. Flag off -> legacy path test.
2. Flag on -> V2 path test.
3. V2 selection returns content for a moved skill task (for example `linkedin` or `job-boards`).
4. No regression in baseline browser task startup (agent initializes, no exceptions).

---

## Validation Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/pytest tests -q
```

---

## Out of Scope

- Broad refactor of browser orchestration flow.
- Removing legacy skills files from `app/services/browser_control/skills/`.

---

## Coding-Agent Tripwires

1. Do not flip code default to `enable_skills_v2=True`.
2. Do not remove legacy fallback path while rollout is flag-gated.
3. Do not inject raw full skills unbounded; continue using current builder path and budget controls.
