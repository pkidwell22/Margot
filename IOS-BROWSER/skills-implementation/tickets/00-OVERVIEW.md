# Skills V2 Coordinator Integration - Overview (REVISED v8)

**Status**: 🟡 Follow-up tickets pending  
**Priority**: P0 - Critical  
**Total Effort**: 12-16 hours (implementation) + 1 hour (content fixes)  
**Updated**: 2026-02-02 (v10 - skill metadata + scaffolding tickets added)

---

## Summary

This ticket series implements a **hybrid skill injection system** for the Margot coordinator. The approach combines deterministic injection (high-confidence skills auto-inject) with model agency (medium-confidence skills available on demand via `read_skill` tool).

---

## Implementation Status

### ✅ Core Implementation (Tickets 01-06)
All core functionality has been implemented. The architecture is sound - scoring, partitioning, frontmatter parsing, and dynamic context injection are wired correctly.

### ✅ Bug Fixes Complete (Tickets 07-14)
Code review identified 8 bugs. All have been implemented:

| Ticket | Bug | Priority | Status | Effort |
|--------|-----|----------|--------|--------|
| **07** | read_skill fails in parallel tool batches | P0 Critical | ✅ Done | 30-45 min |
| **08** | Over-budget skills dropped instead of demoted | P1 High | ✅ Done | 20-30 min |
| **09** | Config validation missing (high > low) | P2 Medium | ✅ Done | 15-20 min |
| **10** | Debug endpoint misreports force_inject | P3 Low | ✅ Done | 15-20 min |
| **11** | settings.skills_dir not wired to singleton | P3 Low | ✅ Done | 10-15 min |
| **12** | Misleading docstring in prompt_builder.py | P4 Trivial | ✅ Done | 5 min |
| **13** | skill_to_response uses wrong attr names | P2 Medium | ✅ Done | 10 min |
| **14** | Non-streaming path missing read_skill intercept | P1 High | ✅ Done | 20 min |

### ✅ Content Fixes Complete (Tickets 15-16)
Codex review + Claude verification found skill content issues. All fixed:

| Ticket | Issue | Priority | Status | Effort |
|--------|-------|----------|--------|--------|
| **15** | Tool name mismatches + trigger tuning | P1 High | ✅ Done | 30 min |
| **16** | Gmail gcloud_ prefix + GA4 revenue triggers | P1 High | ✅ Done | 15 min |

**Ticket 15 fixes:**
1. `email-compose/SKILL.md`: Gmail tool names corrected (was partially wrong)
2. `research-synthesis/SKILL.md`: Added `available_only: true`, fixed `search_web`
3. `ga4-reporting/SKILL.md`: Removed over-broad triggers "sessions", "users"

**Ticket 16 fixes:**
1. `email-compose/SKILL.md`: Changed `gmail_*` → `gcloud_gmail_*` (LLM sees gcloud_ prefix)
2. `ga4-reporting/SKILL.md`: Added "revenue", "sales data", "ecommerce" triggers

### 🟡 Follow-up Fixes Ready (Tickets 17-19)

| Ticket | Issue | Priority | Status | Effort |
|--------|-------|----------|--------|--------|
| **17** | Add Gmail draft tool (gcloud_gmail_create_draft) | P1 High | 🟡 Ready | 60-90 min |
| **18** | Align coordinator prompt tool names + GA4 IDs | P1 High | 🟡 Ready | 30-45 min |
| **19** | Light Exports GA4 ID Alignment | P1 High | 🟡 Ready | 20-30 min |

### 🟡 AppleScript Skills Tickets (Ready)

| Ticket | Title | Priority | Status | Effort |
|--------|-------|----------|--------|--------|
| **20** | AppleScript Execution Tool | P1 High | 🟡 Ready | 90-120 min |
| **21** | Finder & File Ops Skills | P1 High | 🟡 Ready | 90-120 min |
| **22** | Calendar & Reminders Skills | P1 High | 🟡 Ready | 60-90 min |
| **23** | Contacts Skills | P2 Medium | 🟡 Ready | 45-60 min |
| **24** | Media Control Skills | P2 Medium | 🟡 Ready | 45-60 min |
| **25** | System Control Skills | P1 High | 🟡 Ready | 60-90 min |
| **26** | UI + Shell Skills | P2 Medium | 🟡 Ready | 60-90 min |

### 🟡 AppleScript Follow-up Tickets (Ready)

| Ticket | Title | Priority | Status | Effort |
|--------|-------|----------|--------|--------|
| **27** | Expose run_applescript Tool | P0 Critical | 🟡 Ready | 15-20 min |
| **28** | Destructive Guardrails | P1 High | 🟡 Ready | 20-30 min |

### 🟡 Skill Metadata + Scaffolding (OpenClaw Adoption)

| Ticket | Title | Priority | Status | Effort |
|--------|-------|----------|--------|--------|
| **29** | Skill Frontmatter Metadata | P1 High | 🟡 Ready | 90-120 min |
| **30** | Skill Scaffolding Scripts | P2 Medium | 🟡 Ready | 60-90 min |
| **31** | Backfill Skill Metadata | P2 Medium | 🟡 Ready | 45-60 min |

---

## Key Code Anchors

| Component | Location | Lines |
|-----------|----------|-------|
| Tool execution | `app/routers/chat.py` | 934-1040 |
| Parallel execution | `app/routers/chat.py` | ~850-950 |
| read_skill intercept (parallel) | `app/routers/chat.py` | 1083-1086 |
| read_skill intercept (sequential) | `app/routers/chat.py` | 1706-1709 |
| read_skill intercept (non-streaming) | `app/routers/chat.py` | 3433-3436 |
| handle_read_skill() | `app/routers/chat.py` | 131-196 |
| Tool cache build | `app/routers/chat.py` | 401-510 |
| Dynamic context | `app/routers/chat.py` | 1763-1824 |
| Context content build | `app/routers/chat.py` | 1805-1808 |
| System message insert | `app/routers/chat.py` | 1810-1813 |
| inject_memory_context call | `app/routers/chat.py` | 3095-3102 |
| Main endpoint | `app/routers/chat.py` | 2251 |
| Stream with tools | `app/routers/chat.py` | 1238+ |
| Types | `app/services/skills/types.py` | 79-144 |
| Scoring | `app/services/skills_selector.py` | 331-418 |
| Selection | `app/services/skills_selector.py` | 425-557 |
| Partition | `app/services/skills_selector.py` | 667-762 |
| skill_to_response | `app/routers/skills.py` | 756-767 |
| Debug endpoint | `app/routers/skills.py` | 518-632 |
| Config | `app/config.py` | 120-123 |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           User Message                                   │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
                    ┌───────────────────────────────┐
                    │     score_all_candidates()    │
                    │   skills_selector.py:425+     │
                    └───────────────────────────────┘
                                    │
                                    ▼
                    ┌───────────────────────────────┐
                    │       partition_skills()       │
                    │   skills_selector.py:667+     │
                    └───────────────────────────────┘
                                    │
              ┌─────────────────────┴─────────────────────┐
              ▼                                           ▼
┌──────────────────────────┐              ┌──────────────────────────┐
│     <active_skills>      │              │   <available_skills>     │
│   Full content loaded    │              │   Name + description     │
└──────────────────────────┘              └──────────────────────────┘
              │                                           │
              └─────────────────────┬─────────────────────┘
                                    ▼
                    ┌───────────────────────────────┐
                    │  inject_memory_context()      │
                    │  chat.py:1763-1824            │
                    │  Append to context_content    │
                    │  at chat.py:1805-1808         │
                    └───────────────────────────────┘
                                    │
                                    ▼
                    ┌───────────────────────────────┐
                    │  Tool Loop                    │
                    │  Intercepts read_skill at:    │
                    │  - Parallel: 1083-1086        │
                    │  - Sequential: 1706-1709     │
                    │  - Non-streaming: 3433-3436  │
                    └───────────────────────────────┘
```

---

## Actual Type Structure

**From `app/services/skills/types.py:79-144`:**

```python
@dataclass
class SkillMatchReason:
    type: str
    detail: str
    score: int

@dataclass
class SkillMatch:
    name: str
    score: int
    reasons: List[SkillMatchReason]
    token_estimate: int
    max_context_tokens: Optional[int] = None
    allowed_tools: Optional[List[str]] = None
    truncated: bool = False

@dataclass
class SelectedSkill(SkillMatch):
    content: str = ""
    description: str = ""
    force_inject: bool = False      # Added in Ticket 10
    available_only: bool = False    # Added in Ticket 10
```

---

## Ticket Breakdown

### Implementation Tickets (Complete)

| Ticket | Title | Key Anchors | Status |
|--------|-------|-------------|--------|
| 01 | Partition Skills | `types.py:79-144`, `skills_selector.py:425-557` | ✅ |
| 02 | Read Skill Tool | `chat.py:1515-1526`, `chat.py:401-510` | ✅ |
| 03 | Prompt Builder | `chat.py:1763-1824`, `chat.py:1805-1808` | ✅ |
| 04 | Chat Integration | `chat.py:3095-3102`, `chat.py:1515-1526` | ✅ |
| 05 | Config & Debug | `skills.py:518-632`, `config.py:120-123` | ✅ |
| 06 | Initial Skills | `skills_manager.py:501-515` | ✅ |

### Bug Fix Tickets (Complete)

| Ticket | Title | Issue | Status |
|--------|-------|-------|--------|
| **07** | Fix Parallel read_skill | request_context not passed to parallel execution | ✅ |
| **08** | Demote Over-Budget | Skills dropped instead of demoted to available | ✅ |
| **09** | Config Validation | Can set invalid thresholds (high < low) | ✅ |
| **10** | Debug force_inject | Debug endpoint always shows force_inject: false | ✅ |
| **11** | Wire skills_dir | settings.skills_dir not used by singleton | ✅ |
| **12** | Fix Docstring | Says "system prompt" but is dynamic context | ✅ |
| **13** | Fix skill_to_response attrs | Used `_force_inject` instead of `force_inject` | ✅ |
| **14** | Non-streaming read_skill | Missing intercept in non-streaming path | ✅ |

### Content Fix Tickets (Complete)

| Ticket | Title | Issue | Status |
|--------|-------|-------|--------|
| **15** | Skill Content Fixes | Tool names, truncation, triggers | ✅ |
| **16** | Tool Naming + GA4 Triggers | gcloud_ alignment, revenue triggers | ✅ |

### Follow-up Fix Tickets (Ready)

| Ticket | Title | Issue | Status |
|--------|-------|-------|--------|
| **17** | Gmail Draft Tool | Add gcloud_gmail_create_draft | 🟡 Ready |
| **18** | Coordinator Prompt Alignment | Google Cloud tool names + GA4 IDs | 🟡 Ready |
| **19** | Light Exports GA4 ID Alignment | Resolve 344682311 vs 346108691 | 🟡 Ready |

### Skill Metadata + Scaffolding (Planned)

| Ticket | Title | Issue | Status |
|--------|-------|-------|--------|
| **29** | Skill Frontmatter Metadata | Add requires/install/homepage fields + API exposure | 🟡 Ready |
| **30** | Skill Scaffolding Scripts | Add init/package scripts + template SKILL.md | 🟡 Ready |
| **31** | Backfill Skill Metadata | Add metadata to top skills (Firecrawl, AppleScript, etc.) | 🟡 Ready |

---

## File Locations

```
margot-backend/
├── app/
│   ├── config.py                        # :120-123 - settings
│   ├── routers/
│   │   ├── chat.py                      # Primary integration
│   │   │   ├── :131-196                 # handle_read_skill()
│   │   │   ├── :401-510                 # initialize_tools_cache()
│   │   │   ├── :850-950                 # execute_tools_parallel()
│   │   │   ├── :934-1040                # execute_tool_call()
│   │   │   ├── :1083-1086               # read_skill intercept (parallel)
│   │   │   ├── :1238+                   # stream_with_tool_calling()
│   │   │   ├── :1706-1709               # read_skill intercept (sequential)
│   │   │   ├── :1763-1824               # inject_memory_context()
│   │   │   ├── :1805-1808               # context_content build
│   │   │   ├── :2251                    # Main endpoint
│   │   │   ├── :3095-3102               # inject_memory_context() call
│   │   │   └── :3433-3436               # read_skill intercept (non-streaming)
│   │   └── skills.py                    # :518-632 - debug endpoint
│   │       └── :756-767                 # skill_to_response (fixed)
│   ├── mcp/
│   │   ├── tool_definitions.py          # :664-701 - get_skill_tools()
│   │   └── tool_router.py               # :320-351 - _execute_skill_tool()
│   └── services/
│       ├── skills_selector.py           # :331-418 score, :667-762 partition
│       ├── skills_manager.py            # :501-515 discover
│       └── skills/
│           ├── types.py                 # :79-144 types (with force_inject field)
│           └── prompt_builder.py        # Build skill context
├── skills/                              # SKILL.md files (need tool name fixes)
│   ├── email-compose/SKILL.md           # ❌ Wrong Gmail tool names
│   ├── research-synthesis/SKILL.md      # ❌ Wrong web_search → search_web
│   └── ga4-reporting/SKILL.md           # ⚠️ Over-broad triggers
└── tests/
```

---

## Success Metrics

### Implementation (Complete)
- [x] `read_skill` intercepted in all three paths (parallel, sequential, non-streaming)
- [x] Tool added to cache at chat.py:401-510
- [x] Skill context appended at chat.py:1805-1808
- [x] Skills prep called before chat.py:3095
- [x] Debug endpoint enhanced at skills.py:518-632
- [x] Types align with actual types.py:79-144
- [x] skill_to_response handles both attribute styles

### Bug Fixes (Complete)
- [x] Ticket 07: read_skill works in parallel tool batches
- [x] Ticket 08: Over-budget skills demoted to available
- [x] Ticket 09: Config validates high > low
- [x] Ticket 10: Debug endpoint shows correct force_inject
- [x] Ticket 11: settings.skills_dir used by singleton
- [x] Ticket 12: Docstring accurately describes behavior
- [x] Ticket 13: skill_to_response uses correct attributes
- [x] Ticket 14: Non-streaming path has read_skill intercept

### Content Fixes (Required)
- [ ] Ticket 15: Fix tool names in skill files
- [ ] Ticket 15: Decide on read_skill truncation behavior
- [ ] Ticket 15: Tighten over-broad triggers

---

## Rollout Strategy

1. **Fix Ticket 15** - Skill content issues (tool names critical for functionality)
2. Run integration tests
3. Enable with `ENABLE_SKILLS_V2=true` in .env
4. Shadow mode: Log selections without enforcement
5. Gradual rollout: Coordinator first, then other agents
