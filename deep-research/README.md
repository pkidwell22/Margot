# Margot Deep Research

A cutting-edge deep research system inspired by OpenAI Deep Research, Anthropic's multi-agent research system, and Stanford STORM. Built on Margot's existing multi-agent infrastructure.

## Why This Matters

Deep research is one of the most impressive AI agent applications in 2025. Our implementation combines:

- **Anthropic's insight**: Multi-agent systems outperform single agents by 90.2% on research tasks
- **Stanford STORM's approach**: Multi-perspective question asking for comprehensive coverage
- **OpenAI's pipeline**: Clarification → Planning → Research → Synthesis → Citation
- **Margot's unique advantage**: Memory system + hybrid sources (web + Google Drive + Gmail + GA4)

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         DEEP RESEARCH ORCHESTRATOR                           │
│                        (Grok 4.1 Fast - FREE, 2M context)                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │ PHASE 1: QUERY ANALYSIS (5-10 seconds)                               │   │
│  │                                                                       │   │
│  │  User Query ──► Clarification Check ──► Perspective Discovery        │   │
│  │                      │                        │                       │   │
│  │                      ▼                        ▼                       │   │
│  │              (ask follow-ups          (mine 3-5 angles               │   │
│  │               if ambiguous)            from initial search)          │   │
│  │                                               │                       │   │
│  │                                               ▼                       │   │
│  │                                      Research Plan Generation         │   │
│  │                                      (structured outline + queries)   │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                    │                                         │
│                                    ▼                                         │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │ PHASE 2: PARALLEL RESEARCH (30-120 seconds)                          │   │
│  │                                                                       │   │
│  │  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐     │   │
│  │  │ Subagent 1  │ │ Subagent 2  │ │ Subagent 3  │ │ Subagent 4  │     │   │
│  │  │ Perspective │ │ Perspective │ │ Perspective │ │ Perspective │     │   │
│  │  │      A      │ │      B      │ │      C      │ │      D      │     │   │
│  │  │             │ │             │ │             │ │             │     │   │
│  │  │ • Search    │ │ • Search    │ │ • Search    │ │ • Search    │     │   │
│  │  │ • Evaluate  │ │ • Evaluate  │ │ • Evaluate  │ │ • Evaluate  │     │   │
│  │  │ • Extract   │ │ • Extract   │ │ • Extract   │ │ • Extract   │     │   │
│  │  │ • Iterate   │ │ • Iterate   │ │ • Iterate   │ │ • Iterate   │     │   │
│  │  └──────┬──────┘ └──────┬──────┘ └──────┬──────┘ └──────┬──────┘     │   │
│  │         │               │               │               │             │   │
│  │         └───────────────┴───────┬───────┴───────────────┘             │   │
│  │                                 │                                     │   │
│  │                                 ▼                                     │   │
│  │                    Knowledge Graph Builder                            │   │
│  │                    (entities, relationships, sources)                 │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                    │                                         │
│                                    ▼                                         │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │ PHASE 3: SYNTHESIS & REPORT (15-30 seconds)                          │   │
│  │                                                                       │   │
│  │  Findings ──► Gap Analysis ──► Additional Research (if needed)       │   │
│  │      │                                    │                           │   │
│  │      ▼                                    ▼                           │   │
│  │  Cross-Reference ──────────────────► Draft Report                    │   │
│  │      │                                    │                           │   │
│  │      ▼                                    ▼                           │   │
│  │  Citation Agent ◄─────────────────── Final Report                    │   │
│  │  (verify all claims)                  (with citations)               │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Key Features

### 1. Multi-Perspective Research (STORM-inspired)
Instead of a single search, we discover 3-5 distinct perspectives and research each in parallel:
- Academic/Research perspective
- Industry/Practical perspective
- Historical/Context perspective
- Contrarian/Critical perspective
- Future/Trends perspective

### 2. Parallel Subagent Execution
Each perspective gets its own lightweight subagent that:
- Generates perspective-specific search queries
- Executes 3+ tool calls in parallel
- Evaluates result quality and coverage
- Iterates until sufficient information gathered
- Returns compressed findings to orchestrator

### 3. Real-Time Visual Progress
The UI shows the research as it happens:
- Phase progress indicator
- Perspective cards showing subagent status
- Live source feed with favicons
- Facts extracted in real-time
- Knowledge graph visualization (optional)

### 4. Hybrid Source Access (Unique to Margot)
Research draws from multiple source types:
- Web search (Firecrawl)
- Google Drive (user's documents)
- Gmail (relevant emails)
- GA4/GSC (if analytics-related query)
- Memory system (past research, user preferences)

### 5. Citation Verification
Every factual claim in the final report is:
- Matched to a supporting source
- Verified for accuracy
- Formatted with proper citation
- Flagged if unsupported

## Implementation Tickets

| Ticket | Title | Est. Time | Dependencies |
|--------|-------|-----------|--------------|
| DR-001 | Research State Machine & Models | 1.5 hrs | None |
| DR-002 | Perspective Discovery Service | 1 hr | DR-001 |
| DR-003 | Research Subagent Implementation | 2 hrs | DR-001 |
| DR-004 | Parallel Orchestration & SSE Events | 1.5 hrs | DR-002, DR-003 |
| DR-005 | Synthesis & Citation Agent | 1.5 hrs | DR-004 |
| DR-006 | React Research Dashboard | 2 hrs | DR-004 |
| DR-007 | Memory & Hybrid Source Integration | 1 hr | DR-005 |

**Total Estimated Time: 10.5 hours** (1 focused day)

## File Structure

```
margot-backend/
├── app/
│   ├── models/
│   │   └── research.py              # Pydantic models for research state
│   ├── services/
│   │   └── deep_research/
│   │       ├── __init__.py
│   │       ├── orchestrator.py      # Main research coordinator
│   │       ├── perspective.py       # Perspective discovery
│   │       ├── subagent.py          # Research subagent
│   │       ├── knowledge_graph.py   # Entity/relationship tracking
│   │       ├── synthesis.py         # Report generation
│   │       └── citation.py          # Citation verification
│   └── routers/
│       └── research.py              # API endpoints

margot-ui/
├── src/
│   ├── components/
│   │   └── research/
│   │       ├── DeepResearchDashboard.tsx
│   │       ├── PhaseProgress.tsx
│   │       ├── PerspectiveCard.tsx
│   │       ├── SourcesFeed.tsx
│   │       ├── FactsList.tsx
│   │       └── ResearchReport.tsx
│   └── hooks/
│       └── useDeepResearch.ts
```

## API Endpoints

### Start Research
```http
POST /api/research/start
Content-Type: application/json

{
  "query": "What are the latest developments in AI agents for enterprise?",
  "user_id": "user-123",
  "options": {
    "max_perspectives": 4,
    "max_sources_per_perspective": 15,
    "include_drive": true,
    "include_gmail": false,
    "include_memory": true
  }
}
```

### Response (SSE Stream)
```
event: phase_change
data: {"phase": "analyzing", "progress": 5}

event: perspective_discovered
data: {"id": "p1", "name": "Industry", "questions": [...]}

event: subagent_started
data: {"perspective_id": "p1", "status": "searching"}

event: source_found
data: {"title": "...", "domain": "anthropic.com", "relevance": 0.92}

event: fact_extracted
data: {"content": "...", "source_id": "s1", "confidence": 0.88}

event: report_section
data: {"section": "Introduction", "content": "..."}

event: complete
data: {"report_id": "r123", "sources_count": 43, "facts_count": 31}
```

## Configuration

Environment variables (`.env`):
```bash
# Deep Research Settings
DEEP_RESEARCH_MAX_PERSPECTIVES=5
DEEP_RESEARCH_MAX_ITERATIONS=5
DEEP_RESEARCH_SUBAGENT_TIMEOUT=60
DEEP_RESEARCH_PARALLEL_SEARCHES=3

# Model Selection (optional overrides)
DEEP_RESEARCH_ORCHESTRATOR_MODEL=x-ai/grok-4.1-fast
DEEP_RESEARCH_SUBAGENT_MODEL=x-ai/grok-4.1-fast
DEEP_RESEARCH_SYNTHESIS_MODEL=x-ai/grok-4.1-fast
```

## Performance Targets

| Metric | Target | Notes |
|--------|--------|-------|
| Simple research (1-2 perspectives) | < 30 seconds | Basic fact-finding |
| Standard research (3-4 perspectives) | < 90 seconds | Typical use case |
| Deep research (5 perspectives) | < 180 seconds | Comprehensive analysis |
| Sources per research | 20-50 | Across all perspectives |
| Facts extracted | 15-40 | Deduplicated |
| Citation accuracy | > 95% | All claims verified |

## Key Insights from Leading Labs

### Anthropic (most relevant to our architecture)
> "A multi-agent system with Claude Opus 4 as the lead agent and Claude Sonnet 4 subagents 
> outperformed single-agent Claude Opus 4 by 90.2% on our internal research eval."

> "Token usage by itself explains 80% of the performance variance."

> "Parallel tool calling cut research time by up to 90% for complex queries."

### Stanford STORM
> "STORM models the pre-writing stage by (1) discovering diverse perspectives in researching 
> the given topic, (2) simulating conversations where writers carrying different perspectives 
> pose questions to a topic expert grounded on trusted Internet sources."

### OpenAI Deep Research
> "A multi-agent architecture to enrich the prompt with more information about the user's 
> query and what we expect to see in the final research report, before submitting it to 
> a deep research agent."

## Success Criteria

1. **Visual Impact**: Research progress visible in real-time
2. **Quality Output**: Reports with proper citations and structure
3. **Speed**: 90% of research complete in under 2 minutes
4. **Reliability**: Graceful handling of failed searches/subagents
5. **Uniqueness**: Memory integration + hybrid sources differentiates from competitors
