# Skills V2 Coordinator Integration - Overview (REVISED v3)

**Status**: 🟢 Ready for Implementation  
**Priority**: P0 - Critical  
**Total Effort**: 12-16 hours  
**Updated**: 2025-01-30 (v3 - with line-level anchors)

---

## Summary

This ticket series implements a **hybrid skill injection system** for the Margot coordinator. The approach combines deterministic injection (high-confidence skills auto-inject) with model agency (medium-confidence skills available on demand via `read_skill` tool).

---

## Key Code Anchors

| Component | Location | Lines |
|-----------|----------|-------|
| Tool execution | `app/routers/chat.py` | 934-1040 |
| Tool loop (intercept point) | `app/routers/chat.py` | 1515-1526 |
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
| MCP tool definitions | `app/mcp/tool_definitions.py` | 664-701 |
| MCP tool router | `app/mcp/tool_router.py` | 320-351 |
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
                    │   skills_selector.py (new)    │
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
                    │  chat.py:1515-1526            │
                    │  Intercept read_skill BEFORE  │
                    │  execute_tool_call()          │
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
```

---

## Integration Strategy

### 1. read_skill Handling

**Best approach**: Intercept in tool loop at `chat.py:1515-1526` BEFORE `execute_tool_call()`.

Why: `execute_tool_call()` signature (chat.py:934-940) doesn't have request context:
```python
async def execute_tool_call(
    function_name: str, 
    arguments: dict, 
    user_query: str = "", 
    user_id: Optional[str] = None, 
    connection_id: Optional[str] = None
) -> dict
```

Adding request context would require signature changes across call sites.

### 2. Tool List

**Location**: `initialize_tools_cache()` at `chat.py:401-510`

Currently assembles: search, Desktop Commander, GitHub, Google Cloud, Knowledge tools, Browser agentic tool. No skill tools.

Add `read_skill` here (always present, guarded at runtime).

### 3. Dynamic Context

**Location**: `inject_memory_context()` at `chat.py:1763-1824`

Context built at:
```python
# chat.py:1805-1808
context_content = f"## Session Info\n{date_context}\n\n## User Context\n{memory_context}"
```

**Insertion options**:
- Append skill context to `context_content` at 1805-1808
- Insert separate system message after 1810-1813

### 4. Skills Prep

**Call site**: Before `inject_memory_context()` at `chat.py:3095-3102`

Best place to:
1. Call `score_all_candidates()`
2. Call `partition_skills()`
3. Build skill context
4. Pass to `inject_memory_context()`

---

## Ticket Breakdown

| Ticket | Title | Key Anchors |
|--------|-------|-------------|
| 01 | Partition Skills | `types.py:79-144`, `skills_selector.py:425-557` |
| 02 | Read Skill Tool | `chat.py:1515-1526`, `chat.py:401-510` |
| 03 | Prompt Builder | `chat.py:1763-1824`, `chat.py:1805-1808` |
| 04 | Chat Integration | `chat.py:3095-3102`, `chat.py:1515-1526` |
| 05 | Config & Debug | `skills.py:518-632`, `config.py:120-123` |
| 06 | Initial Skills | `skills_manager.py:501-515` |

**Critical Path**: 01 → 02 + 03 (parallel) → 04 → 05 + 06 (parallel)

---

## File Locations

```
margot-backend/
├── app/
│   ├── config.py                        # :120-123 - settings
│   ├── routers/
│   │   ├── chat.py                      # Primary integration
│   │   │   ├── :401-510                 # initialize_tools_cache()
│   │   │   ├── :934-1040                # execute_tool_call()
│   │   │   ├── :1238+                   # stream_with_tool_calling()
│   │   │   ├── :1515-1526               # Tool loop (intercept point)
│   │   │   ├── :1763-1824               # inject_memory_context()
│   │   │   ├── :1805-1808               # context_content build
│   │   │   ├── :2251                    # Main endpoint
│   │   │   └── :3095-3102               # inject_memory_context() call
│   │   └── skills.py                    # :518-632 - debug endpoint
│   ├── mcp/
│   │   ├── tool_definitions.py          # :664-701 - get_skill_tools()
│   │   └── tool_router.py               # :320-351 - _execute_skill_tool()
│   └── services/
│       ├── skills_selector.py           # :331-418 score, :425-557 select
│       ├── skills_manager.py            # :501-515 discover
│       └── skills/
│           └── types.py                 # :79-144 types
├── skills/                              # SKILL.md files
└── tests/
```

---

## Success Metrics

- [ ] `read_skill` intercepted at chat.py:1515-1526
- [ ] Tool added to cache at chat.py:401-510
- [ ] Skill context appended at chat.py:1805-1808
- [ ] Skills prep called before chat.py:3095
- [ ] Debug endpoint enhanced at skills.py:518-632
- [ ] Types align with actual types.py:79-144
