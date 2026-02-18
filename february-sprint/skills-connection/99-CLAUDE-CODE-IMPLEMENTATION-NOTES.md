# Skills Connection - Implementation Notes

Use this file as ambiguity resolution during implementation.

## Defaults and Clarifications

1. **Canonical skill root after migration**
   - Use `margot-backend/skills/` as the runtime source of truth.
2. **Move semantics**
   - Treat sprint browser skills as content to relocate (not permanent dual-home sync).
3. **Feature flag safety**
   - Keep `enable_skills_v2` default false in code; activate by environment.
4. **Backward compatibility**
   - Legacy browser-control skill path must still work with V2 off.
5. **Validation before deletion**
   - Validate discovery in backend location before removing sprint source folders.
6. **Target runtime path**
   - Prioritize Ralph browser-control path (`app/services/browser_control/agent.py`) for this sprint.
7. **Deployment strategy**
   - Activate with `ENABLE_SKILLS_V2=true` per environment; do not rely on code-default changes.

## Common Failure Modes to Avoid

- Moving files without rerunning SkillsManager validation.
- Enabling V2 by changing code default instead of environment rollout.
- Logging full skill markdown bodies in production logs.
- Breaking legacy fallback path while adding V2 logs/wiring.
- Editing BrowserAgentV2 behavior as part of this scope.

## Quick Reviewer Checklist

- [ ] 31 folders moved from `february-sprint/browser-skills/` to `margot-backend/skills/`.
- [ ] `SkillsManager('skills').discover_skills(validate=True)` passes after move.
- [ ] Flag-off path still loads legacy browser-control skills.
- [ ] Flag-on path selects/injects V2 skills for browser tasks.
- [ ] Logs include mode + selected skills, with no raw skill body output.
