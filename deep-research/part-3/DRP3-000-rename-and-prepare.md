# DRP3-000: Rename Current System to "Light Research" & Prepare for Deep Research V2

## Overview

Rename the current specialized four-agent system (Part 2) to "Light Research" and prepare the codebase for the new "Deep Research V2" implementation. This positions Light Research as a cost-effective middle tier between standard Margot and the more comprehensive Deep Research V2.

## Motivation

The current implementation works well and provides value. Rather than replacing it, we should:
1. Keep it as "Light Research" - fast, cheap (~$0.01), good for quick multi-perspective queries
2. Build "Deep Research V2" as the premium tier - thorough, slightly more expensive (~$0.016), with cross-pollination and dynamic angles
3. Give users choice based on their needs

### Research Tier Comparison

| Feature | Standard Margot | Light Research | Deep Research V2 |
|---------|-----------------|----------------|------------------|
| Agents | 1 (Grok) | 4 specialized | 4 independent |
| Research depth | Single perspective | Role-based perspectives | Angle-based complete research |
| Qualifying questions | No | No | Yes (when needed) |
| Cross-pollination | N/A | No | Yes (Round 2) |
| Source credibility | Basic | Basic | Required (4-tier) |
| Criticism search | Optional | Optional | Required |
| Report length | Varies | ~200-400 words/agent | 500-1500 words/agent |
| Synthesis | N/A | Basic combination | Consensus/disagreement analysis |
| Est. time | 5-15s | 30-60s | 90-180s |
| Est. cost | ~$0.001 | ~$0.01 | ~$0.016 |
| Best for | Quick questions | Multi-perspective overview | Thorough research |

## Requirements

### 1. Backend Renames

#### 1.1 Directory Structure

```
margot-backend/app/services/
├── light_research/                    # RENAMED from deep_research/
│   ├── __init__.py
│   ├── config.py                      # Light research config
│   ├── specialized_orchestrator.py    # Keep as-is (4 specialized agents)
│   ├── base_subagent.py
│   ├── explorer.py
│   ├── analyst.py
│   ├── synthesizer.py
│   ├── specialist.py
│   ├── specialized_synthesis.py
│   └── knowledge_graph.py
│
├── deep_research_v2/                  # NEW directory for Part 3
│   ├── __init__.py
│   ├── config.py
│   ├── orchestrator.py                # DRP3-006
│   ├── state.py                       # DRP3-006
│   ├── prompt_manager.py              # DRP3-006
│   ├── researcher_agent.py            # DRP3-002
│   ├── tool_access.py                 # DRP3-003
│   ├── research_methodology.py        # DRP3-004
│   ├── search_strategy.py             # DRP3-004
│   ├── insight_generator.py           # DRP3-004
│   ├── source_assessor.py             # DRP3-004
│   ├── cross_pollination.py           # DRP3-005
│   ├── summary_extractor.py           # DRP3-005
│   ├── report_merger.py               # DRP3-005
│   └── synthesis_service.py           # DRP3-007
```

#### 1.2 Router Updates

**Current** (`app/routers/chat.py`):
```python
# Rename flag
use_deep_research: bool = False  # OLD
```

**Updated**:
```python
# Research tier selection
research_mode: Optional[str] = None  # None, "light", "deep"

# Or keep backward compatibility with new field
use_light_research: bool = False
use_deep_research: bool = False  # Will use V2 when implemented
```

#### 1.3 API Endpoint Updates

| Current | New |
|---------|-----|
| `POST /api/specialized-research/start` | `POST /api/light-research/start` |
| `GET /api/specialized-research/{id}/stream` | `GET /api/light-research/{id}/stream` |
| `GET /api/specialized-research/{id}/status` | `GET /api/light-research/{id}/status` |
| `GET /api/specialized-research/{id}/report` | `GET /api/light-research/{id}/report` |

**New endpoints for Deep Research V2**:
| Endpoint | Purpose |
|----------|---------|
| `POST /api/deep-research/start` | Start deep research (may return qualifying Qs) |
| `POST /api/deep-research/{id}/continue` | Continue after qualifying questions |
| `GET /api/deep-research/{id}/stream` | SSE progress stream |
| `GET /api/deep-research/{id}/status` | Current status |
| `GET /api/deep-research/{id}/report` | Final report |

#### 1.4 Config Updates

**light_research/config.py**:
```python
LIGHT_RESEARCH_CONFIG = {
    "name": "Light Research",
    "description": "Fast multi-perspective research with 4 specialized agents",
    "agents": {
        "explorer": "google/gemini-2.0-flash-001",
        "analyst": "google/gemini-2.0-flash-001", 
        "synthesizer": "deepseek/deepseek-chat",
        "specialist": "deepseek/deepseek-chat",
    },
    "orchestrator": "x-ai/grok-4.1-fast",
    "max_iterations": 5,
    "timeout_seconds": 90,
    "estimated_cost": 0.01,
    "estimated_time_seconds": 45,
}
```

**deep_research_v2/config.py**:
```python
DEEP_RESEARCH_V2_CONFIG = {
    "name": "Deep Research V2",
    "description": "Thorough research with independent researchers, qualifying questions, and cross-pollination",
    "agents": {
        "agent_1": "google/gemini-2.5-flash",
        "agent_2": "minimax/minimax-m2",
        "agent_3": "zhipu-ai/glm-4.6",
        "agent_4": "deepseek/deepseek-v3.2-exp",
    },
    "orchestrator": "x-ai/grok-4.1-fast",
    "min_searches": 5,
    "max_searches": 12,
    "require_criticism_search": True,
    "require_source_credibility": True,
    "min_report_words": 500,
    "max_report_words": 1500,
    "round_2": {
        "enabled": True,
        "summary_length": 150,
        "max_searches": 3,
        "timeout_seconds": 30,
    },
    "tool_access": "READ_ONLY",
    "estimated_cost": 0.016,
    "estimated_time_seconds": 150,
}
```

### 2. Frontend Renames

#### 2.1 Component Renames

| Current | New |
|---------|-----|
| `DeepResearchProgress.tsx` | `LightResearchProgress.tsx` |
| `DeepResearchProgress.css` | `LightResearchProgress.css` |
| `SpecializedResearchDashboard.tsx` | `LightResearchDashboard.tsx` |
| `specialized-research/` folder | `light-research/` folder |

**New components for Deep Research V2**:
- `DeepResearchV2Progress.tsx`
- `DeepResearchV2Dashboard.tsx`
- `deep-research-v2/` folder

#### 2.2 Hook Updates

| Current | New |
|---------|-----|
| `useSpecializedResearch.ts` | `useLightResearch.ts` |
| `deepResearchProgress` state | `lightResearchProgress` state |

**New hooks**:
- `useDeepResearchV2.ts`
- `deepResearchV2Progress` state in `useChat.ts`

#### 2.3 UI Menu Updates

**Slash Command Menu** (ChatInput.tsx):
```typescript
const SLASH_COMMANDS = [
  { 
    id: 'light-research', 
    label: 'Light Research', 
    description: 'Fast 4-agent research (~45s, ~$0.01)',
    icon: '🔍'
  },
  { 
    id: 'deep-research', 
    label: 'Deep Research', 
    description: 'Thorough research with cross-pollination (~2-3min, ~$0.02)',
    icon: '🔬'
  },
  // ... other commands
];
```

#### 2.4 ChatRequest Updates

```typescript
interface ChatRequest {
  messages: Message[];
  user_id: string;
  conversation_id?: string;
  
  // Research modes (mutually exclusive)
  use_light_research?: boolean;   // NEW name
  use_deep_research?: boolean;    // Will trigger V2 when ready
  
  // Deep Research V2 specific
  research_id?: string;           // For continuing after qualifying Qs
  
  // Legacy (deprecated, maps to use_light_research)
  use_specialized_research?: boolean;
}
```

### 3. SSE Event Updates

#### Light Research Events (unchanged, just renamed prefix)
- `light_research_started`
- `light_subagent_started`
- `light_subagent_progress`
- `light_subagent_complete`
- `light_research_complete`

#### Deep Research V2 Events (new)
- `deep_v2_qualifying` - Asking clarifying questions
- `deep_v2_angles_generated` - 4 angles assigned
- `deep_v2_round1_started`
- `deep_v2_agent_started` (agent_id, angle, model)
- `deep_v2_agent_search` (agent_id, query, phase)
- `deep_v2_agent_source` (agent_id, source)
- `deep_v2_agent_complete` (agent_id, report_preview)
- `deep_v2_round1_complete`
- `deep_v2_round2_started`
- `deep_v2_summaries_extracted`
- `deep_v2_round2_agent_started`
- `deep_v2_round2_agent_complete`
- `deep_v2_round2_complete`
- `deep_v2_synthesizing`
- `deep_v2_complete`
- `deep_v2_error`

### 4. Database Updates

No schema changes needed - both systems use same conversation storage.

### 5. Documentation Updates

#### agents.md Updates

Add new section:
```markdown
## Research Tiers

Margot offers three research capabilities:

### Standard Chat
- Single model (Grok 4.1 Fast)
- Tool access for real-time data
- Best for: Quick questions, tasks, conversations

### Light Research
- 4 specialized agents (Explorer, Analyst, Synthesizer, Specialist)
- Parallel execution (~45 seconds)
- ~$0.01 per query
- Best for: Multi-perspective overviews, quick research

### Deep Research V2
- 4 independent researchers with dynamic angle assignment
- Qualifying questions for ambiguous queries
- Cross-pollination between agents
- Required criticism searches and source credibility
- ~2-3 minutes
- ~$0.02 per query
- Best for: Thorough research, academic topics, complex questions
```

## Implementation Steps

### Phase 1: Renames (Backend)
1. [ ] Copy `deep_research/` to `light_research/`
2. [ ] Update all imports in `light_research/` files
3. [ ] Create new router `light_research.py`
4. [ ] Update `chat.py` to use `use_light_research` flag
5. [ ] Add backward compatibility for `use_deep_research` → `use_light_research`
6. [ ] Update config with `LIGHT_RESEARCH_CONFIG`

### Phase 2: Renames (Frontend)
1. [ ] Rename components and hooks
2. [ ] Update imports throughout app
3. [ ] Update slash command menu
4. [ ] Update ChatRequest type
5. [ ] Update SSE event handlers

### Phase 3: Prepare V2 Structure
1. [ ] Create `deep_research_v2/` directory
2. [ ] Create placeholder `__init__.py`
3. [ ] Create `config.py` with `DEEP_RESEARCH_V2_CONFIG`
4. [ ] Create router `deep_research_v2.py` (returns "Coming Soon")
5. [ ] Add `/deep-research` disabled option in UI

### Phase 4: Documentation
1. [ ] Update agents.md with research tiers
2. [ ] Update README files
3. [ ] Add migration notes

## Files to Create/Modify

### Backend - Create
- `app/services/light_research/` (copy from deep_research)
- `app/services/deep_research_v2/__init__.py`
- `app/services/deep_research_v2/config.py`
- `app/routers/light_research.py`
- `app/routers/deep_research_v2.py` (placeholder)

### Backend - Modify
- `app/routers/chat.py` (flag renames)
- `app/main.py` (register new routers)

### Frontend - Rename
- `LightResearchProgress.tsx` (from DeepResearchProgress)
- `LightResearchProgress.css`
- `useLightResearch.ts` (from useSpecializedResearch)
- `light-research/` folder

### Frontend - Modify
- `ChatInput.tsx` (slash commands)
- `useChat.ts` (state renames)
- `types.ts` (ChatRequest updates)

### Documentation
- `agents.md`
- `README.md` files

## Acceptance Criteria

- [ ] Light Research works exactly as current system
- [ ] `use_light_research` flag triggers Light Research
- [ ] `use_deep_research` flag reserved for V2 (shows "Coming Soon" or falls back to Light)
- [ ] Slash command menu shows both options
- [ ] All tests pass
- [ ] No breaking changes to existing functionality
- [ ] Documentation updated

## Rollback Plan

If issues arise:
1. Revert file renames
2. Restore original `deep_research/` directory
3. Revert flag changes in chat.py

## Effort Estimate

**3-4 hours total**
- Backend renames: 1.5 hours
- Frontend renames: 1 hour
- V2 structure setup: 30 minutes
- Documentation: 30 minutes
- Testing: 30 minutes

## Dependencies

None - this is preparation work before DRP3-001.

## Notes

- Keep the old `deep_research/` directory temporarily until V2 is complete
- Consider adding feature flag for gradual rollout of V2
- Light Research remains the default when user just wants "research mode"
