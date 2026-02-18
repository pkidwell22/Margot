# LOBSTER2-001: Unified Skill Inventory API

Time estimate (aggressive): 6 hours

## Problem statement

Orchestrator skills and browser skills still have split inventory paths (`SkillsManager`, generated skills registry, and browser legacy registry). This causes metadata drift, inconsistent discovery, and non-deterministic behavior between coordinator and browser runs.

## Scope

- Define one canonical inventory interface for static skills and generated skills.
- Make browser legacy registry delegate through the canonical interface.
- Keep current APIs backward compatible (`/skills`, generated skill tools, browser skill loading).

## Non-goals

- No scoring or threshold changes (handled in LOBSTER2-002).
- No tool policy enforcement changes (handled in LOBSTER2-003).
- No browser recovery logic changes.

## Dependencies

- Upstream: none.
- Downstream: LOBSTER2-002, LOBSTER2-003, LOBSTER2-006, LOBSTER2-007, LOBSTER2-009.

## Files/modules likely touched (exact paths)

- `margot-backend/app/services/skills_manager.py`
- `margot-backend/app/services/skill_registry.py`
- `margot-backend/app/services/browser_control/skills/registry.py`
- `margot-backend/app/routers/chat.py`
- `margot-backend/app/routers/skills.py`
- `margot-backend/tests/test_skills_manager.py`
- `margot-backend/tests/test_skills_api.py`
- `margot-backend/tests/integration/test_skills_integration.py`

## Execution artifact

- `CLAUDE-CODE-PROMPT.md` - paste-ready deterministic implementation prompt for Claude Code.

## Data/contracts/events affected

- Canonical inventory payload for each skill: `name`, `description`, `source`, `agent_types`, `allowed_tools`, `tags`, `domains`, `url_patterns`, `max_context_tokens`.
- Source field values standardized: `static_skill`, `generated_skill`, `browser_legacy_alias`.
- New telemetry event: `skills.inventory.refreshed` with counts by source.

## Acceptance criteria (pass/fail)

- Pass: coordinator and browser inventory calls return identical metadata for shared skills.
- Pass: generated skills are visible through the same inventory adapter used by browser selection.
- Pass: legacy browser skill calls still work when `enable_skills_v2=false`.
- Pass: `tests/test_skills_manager.py`, `tests/test_skills_api.py`, and `tests/integration/test_skills_integration.py` stay green.
- Fail: any skill appears in one runtime but not the other without explicit source filtering.
