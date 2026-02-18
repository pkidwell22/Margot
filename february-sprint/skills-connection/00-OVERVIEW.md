# Browser Skills Connection - Implementation Overview

**Sprint**: February 2026  
**Project**: Margot (private)  
**Goal**: Move February browser skills into backend `skills/`, wire them into browser runtime selection, and roll out safely with observability and tests.

---

## Scope Decision

This plan uses a **single source of truth** for browser skills:

1. Move skill folders from `margot/february-sprint/browser-skills/` to `margot-backend/skills/`.
2. Keep discovery rooted in backend `skills/` (no permanent dual-directory runtime support required for this sprint).
3. Activate browser runtime usage through Skills V2 for Ralph/browser-control flows with feature-flag rollout.

### Architecture Constraints (Source-of-Truth)

- Browser automation has multiple paths; this sprint targets **Ralph browser-control** wiring first:
  - `margot-backend/app/services/browser_control/agent.py`
  - `margot-backend/app/services/browser_control/ralph_loop.py`
- Legacy markdown skills under `app/services/browser_control/skills/*.md` remain as fallback while V2 is disabled.
- `margot-backend/skills/` is the canonical Skills V2 root used by `SkillsManager`.

---

## Why This Sprint

- Browser skill content exists and validates, but Ralph browser-control still defaults to legacy behavior unless Skills V2 is enabled.
- Sprint browser skills are not yet in backend's canonical skill directory.
- We need consistent runtime selection/injection behavior, plus safe rollout and clear verification.

---

## Ticket Sequence

| # | Ticket | Effort | Dependencies |
|---|--------|--------|--------------|
| 01 | Move February Browser Skills into Backend `skills/` | 60m | None |
| 02 | Skills V2 Activation Path for Ralph Browser Control | 90m | 01 |
| 03 | Browser Skill Selection/Injection Hardening | 90m | 01, 02 |
| 04 | Observability and Safety Guardrails | 60m | 02, 03 |
| 05 | Test Matrix and Rollout Plan | 120m | 01-04 |

Execution rule: do not begin ticket N+1 until ticket N acceptance criteria pass.

---

## Existing Files in Scope

- `margot/february-sprint/browser-skills/` (source pack, 31 skills)
- `margot-backend/skills/` (destination canonical skill directory)
- `margot-backend/app/config.py`
- `margot-backend/app/main.py`
- `margot-backend/app/services/skills_manager.py`
- `margot-backend/app/services/skills_selector.py`
- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_control/skills/registry.py`
- `margot-backend/tests/` (new/updated tests)

---

## Non-Goals

- No permanent multi-directory runtime skill discovery for this sprint.
- No scoring-weight retune unless required to restore behavior parity.
- No removal of legacy browser skill files during initial rollout.

---

## Guardrails

- Keep `enable_skills_v2` default **false** in code for safe rollout; enable via environment per deployment.
- No destructive git/history operations.
- Do not break legacy fallback path while V2 flag is off.
- Skill metadata must not widen tool permissions beyond existing browser-control safety controls.
- Treat backend `skills/` as the canonical runtime source after migration.

---

## Implementation Handoff Checklist

- [ ] Ticket 01: move complete + validation evidence captured.
- [ ] Ticket 02: flag-gated V2 activation verified in code and logs.
- [ ] Ticket 03: selection/injection hardening and no-skill fallback verified.
- [ ] Ticket 04: startup/runtime logs reviewed for safe observability.
- [ ] Ticket 05: tests green + staging rollout checklist complete.

---

## Definition of Done (Sprint-Level)

- [ ] All 31 February browser skills are present under `margot-backend/skills/` with valid `SKILL.md` files.
- [ ] Browser-control path (Ralph) uses Skills V2 selection/injection when feature flag is enabled.
- [ ] Legacy behavior still works when `enable_skills_v2=false`.
- [ ] Logs clearly show skill discovery and selection behavior during startup and browser runs.
- [ ] Unit/integration tests cover migration assumptions, selection, and browser injection paths.
