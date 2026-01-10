# Scout Skills System — Runtime Configuration via Agent Skills

## Project Overview

**Scout Skills** extends the PageSpeed Insights agent with Anthropic's open Agent Skills specification, enabling surgical, runtime-configurable behavior modifications without code redeployment. This allows Patrick to tune audit logic, task prioritization, client configurations, and report templates from within the desktop app.

## Why Skills for Scout?

1. **Surgical Modifications**: Adjust audit mappings, exclusion rules, or priority weights on the fly
2. **Client-Specific Customization**: Different clients have different needs—skills let you tailor behavior per client
3. **No Redeployment**: Test changes immediately in the desktop app without backend restarts
4. **Portable**: Same skill format works in Margot, Claude Code, and API
5. **Progressive Disclosure**: Skills load only when needed, keeping base context lean

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  STARTUP                                                                    │
│  Scan /skills directory → Extract name + description from each SKILL.md   │
│  Inject skill metadata into coordinator system prompt                       │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  USER REQUEST                                                               │
│  "Run Scout audit for Gate Depot with aggressive performance thresholds"   │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  SKILL MATCHING                                                             │
│  Grok 4.1 Fast evaluates: which skills are relevant?                       │
│  Matches: scout-audit, gate-depot-config, performance-thresholds            │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  SKILL LOADING                                                              │
│  Coordinator calls load_skill("scout-audit") → Full SKILL.md into context  │
│  Coordinator calls load_skill("gate-depot-config") → Client config loaded  │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  EXECUTION                                                                  │
│  Scout runs with skill-injected configuration and behavior                  │
│  Scripts in skills/scout-audit/scripts/ can be executed as needed           │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Skill Types for Scout

| Skill | Purpose | Mutability |
|-------|---------|------------|
| `scout-audit` | Core audit workflow instructions | Rarely changed |
| `audit-mappings` | PSI audit → Task mappings | Frequently tuned |
| `priority-thresholds` | Score → Priority cutoffs | Per-run configurable |
| `gate-depot-config` | Gate Depot client settings | Client-specific |
| `light-exports-config` | Light Exports client settings | Client-specific |
| `report-template` | Google Doc report structure | Occasionally updated |
| `email-template` | Summary email format | Occasionally updated |

## Directory Structure

```
margot-backend/
├── app/
│   ├── services/
│   │   ├── skills_manager.py      # NEW: Skill discovery & loading
│   │   └── scout_service.py       # MODIFIED: Skill-aware execution
│   └── routers/
│       └── skills.py              # NEW: API endpoints for skills
├── skills/                        # NEW: Skills directory
│   ├── scout-audit/
│   │   ├── SKILL.md
│   │   └── scripts/
│   │       └── validate_config.py
│   ├── audit-mappings/
│   │   ├── SKILL.md
│   │   └── references/
│   │       └── default_mappings.json
│   ├── gate-depot-config/
│   │   └── SKILL.md
│   └── ...
└── tests/
    └── test_skills_manager.py
```

## Ticket Breakdown

| Ticket | Title | Effort | Dependencies |
|--------|-------|--------|--------------|
| 01 | Skills Manager Core | 4h | None |
| 02 | System Prompt Integration | 2h | 01 |
| 03 | Skill Loading Tool | 2h | 01 |
| 04 | Scout Audit Skill | 3h | 01, 02, 03 |
| 05 | Audit Mappings Skill | 2h | 04 |
| 06 | Client Config Skills | 2h | 04 |
| 07 | Skills API Endpoints | 2h | 01 |
| 08 | Desktop App Integration | 3h | 07 |
| 09 | Testing & Validation | 2h | All |

**Total Estimated Effort:** 22 hours

## Success Criteria

1. Skills discovered on startup with metadata injected into system prompt
2. Grok 4.1 Fast can load relevant skills on demand
3. Scout audit behavior modifiable via skill edits (no code changes)
4. Client configurations stored as skills
5. Desktop app UI for viewing/editing skills
6. All existing Scout functionality preserved
7. <100 tokens per skill in base system prompt

## Relationship to Margot

This implementation serves as a proof-of-concept for skills in Margot:
- Same `SkillsManager` class can be shared
- Same skill format (SKILL.md with frontmatter)
- Same progressive disclosure pattern
- Once validated here, adopt for Margot coordinator
