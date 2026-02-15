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

## Common Failure Modes to Avoid

- Moving files without rerunning SkillsManager validation.
- Enabling V2 by changing code default instead of environment rollout.
- Logging full skill markdown bodies in production logs.
- Breaking legacy fallback path while adding V2 logs/wiring.
