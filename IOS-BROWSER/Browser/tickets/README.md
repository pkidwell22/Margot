# Skills Framework Implementation Tickets

## Overview

This ticket set implements a unified skills framework for Margot that works across Browser, Coordinator, Desktop, and Research agents.

## ⚠️ Pre-Implementation Landmines (Resolved)

These issues were identified during review and have been addressed in the tickets:

| Issue | Affected Tickets | Resolution |
|-------|-----------------|------------|
| `get_skill()` returns `SkillMetadata`, not dict with content | 03, 06 | Use `get_skill_with_content()` (new method in Ticket 02) |
| `allowed-tools` vs `allowed_tools` mismatch | 02, 08 | Support both, normalize to snake_case |
| `get_skill_for_task()` doesn't exist | 05 | Adapt to actual existing skill loading method |
| `SkillsManager()` doesn't auto-discover | 03, 06 | Use `get_skills_manager()` singleton |
| Glob `[abc]` not actually supported | 00, 03 | Removed from spec - only `*`, `**`, `?` |
| `list_skills()` returns dicts, not metadata | 02 | Use `self.skills.values()` directly |
| Config path relative to CWD | 02, 05 | Use `settings.SKILLS_DIR` |
| `_tool_executor.execute()` doesn't exist | 05 | Integrate into actual existing method |
| Re-eval per-step vs loop boundary | 05 | Use orchestrator's loop boundary callbacks |
| Debug endpoint hides filtered skills | 06 | Added `include_zero_score=True` |
| Validation rejects localhost | 08 | Allow localhost, 127.0.0.1, IPs |

---

## Execution Order

```
Phase 1: Foundation
├── 01-CORE-TYPES.md         [~1h]  ← Start here
└── 02-EXTEND-SKILLS-MANAGER.md [~2h]

Phase 2: Core Logic (can run in parallel)
├── 03-SKILL-SELECTOR-SERVICE.md [~4h]
└── 04-MIGRATE-BROWSER-SKILLS.md [~2h]

Phase 3: Integration
├── 05-BROWSER-AGENT-INTEGRATION.md [~4h]
└── 06-DEBUG-SELECT-ENDPOINT.md [~1.5h]

Phase 4: Polish (can run in parallel)
├── 07-COORDINATOR-PROMPT-FILTERING.md [~2h]
├── 08-TELEMETRY-AND-VALIDATION.md [~2h]
└── 09-TESTING-AND-FEATURE-FLAG.md [~3h]
```

## Dependency Graph

```
01 ──┬──► 02 ──┬──► 03 ──┬──► 05 ──► 09
     │         │         │
     │         └──► 04 ──┘
     │
     └──► 07
     │
     └──► 08
     
06 ◄── 03 (standalone debugging)
```

## Tickets Summary

| # | Name | Priority | Effort | Depends On |
|---|------|----------|--------|------------|
| 00 | SKILL.md Template Spec | P0 | 30m | - |
| 01 | Core Types Module | P0 | 1h | - |
| 02 | Extend SkillsManager | P0 | 2h | 01 |
| 03 | Skill Selector Service | P0 | 4h | 01, 02 |
| 04 | Migrate Browser Skills | P1 | 2h | 02 |
| 05 | Browser Agent Integration | P0 | 4h | 01, 03, 04 |
| 06 | Debug Select Endpoint | P1 | 1.5h | 01, 02, 03 |
| 07 | Coordinator Prompt Filtering | P2 | 2h | 01 |
| 08 | Telemetry and Validation | P2 | 2h | 01 |
| 09 | Testing and Feature Flag | P1 | 3h | 05 |

**Total Estimated Effort:** ~22 hours

## Files Created/Modified

### New Files
- `margot-backend/app/services/skills/types.py`
- `margot-backend/app/services/skills_selector.py`
- `margot-backend/skills/linkedin-jobs/SKILL.md`
- `margot-backend/skills/linkedin-apply/SKILL.md`
- `margot-backend/skills/README.md`
- `margot-backend/tests/test_skills_selector.py`
- `margot-backend/tests/integration/test_skills_integration.py`
- `margot-backend/tests/e2e/test_browser_with_skills.py`

### Modified Files
- `margot-backend/app/services/skills_manager.py`
- `margot-backend/app/routers/skills.py`
- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_control/orchestrator.py`
- `margot-backend/app/services/coordinator_prompts.py`
- `margot-backend/app/mcp/tools/skill_tools.py`
- `margot-backend/app/core/config.py`
- `margot-backend/scripts/validate_skills.py`
- `margot-ui/src/services/skillsApi.ts`

## Feature Flag

All new functionality is gated behind `ENABLE_SKILLS_V2`:

```python
# In config.py
ENABLE_SKILLS_V2: bool = False  # Default off

# Usage
if settings.ENABLE_SKILLS_V2:
    selection = select_skills(...)
else:
    content = legacy_load_skill(...)
```

## Quick Start

1. **Read spec first:**
   ```bash
   cat tickets/00-SKILL-TEMPLATE-SPEC.md
   ```

2. **Start with Ticket 01:**
   ```bash
   cat tickets/01-CORE-TYPES.md
   # Implement types.py
   ```

3. **Run validation after each ticket:**
   ```bash
   python -m pytest tests/test_skills_selector.py -v
   ```

4. **Enable feature flag when ready:**
   ```bash
   export ENABLE_SKILLS_V2=true
   ```
