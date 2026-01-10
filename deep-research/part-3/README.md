# Deep Research V2: Independent Researchers with Cross-Pollination

This implementation creates "Deep Research V2" - a comprehensive research system with independent researchers, dynamic angle generation, and inter-agent cross-pollination. The current Part 2 system is renamed to "Light Research" as a faster, cost-effective middle tier.

## Research Tiers

| Tier | Agents | Time | Cost | Best For |
|------|--------|------|------|----------|
| **Standard Margot** | 1 (Grok) | 5-15s | ~$0.001 | Quick questions, tasks |
| **Light Research** | 4 specialized | 30-60s | ~$0.01 | Multi-perspective overview |
| **Deep Research V2** | 4 independent | 90-180s | ~$0.016 | Thorough research |

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           User Query                                     │
│                    "Research quantum computing"                          │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │
                     ┌────────────▼────────────┐
                     │    Margot (Grok 4.1)    │
                     │      ORCHESTRATOR       │
                     │                         │
                     │ 1. Ask qualifying Qs    │
                     │ 2. Generate 4 angles    │
                     │ 3. Assign to agents     │
                     └────────────┬────────────┘
                                  │
          ┌───────────────────────┼───────────────────────────────┐
          │                       │                               │
          │    "Angle 1:          │    "Angle 2:                  │
          │    Technical          │    Commercial                 │
          │    fundamentals"      │    applications"              │
          │                       │                               │
     ┌────▼────┐            ┌─────▼─────┐            ┌───────────▼───────┐
     │ Gemini  │            │  MiniMax  │            │      GLM-4.6      │
     │  2.5    │            │    M2     │            │                   │
     │  Flash  │            │           │            │  "Angle 3:        │
     │ (FREE)  │            │           │            │   Research &      │
     │         │            │           │            │   academia"       │
     │ FULL    │            │ FULL      │            │                   │
     │RESEARCH │            │ RESEARCH  │            │ FULL RESEARCH     │
     └────┬────┘            └─────┬─────┘            └─────────┬─────────┘
          │                       │                            │
          │                  ┌────▼─────┐                      │
          │                  │ DeepSeek │                      │
          │                  │  V3.2    │                      │
          │                  │   Exp    │                      │
          │                  │          │                      │
          │                  │"Angle 4: │                      │
          │                  │ Future & │                      │
          │                  │ risks"   │                      │
          │                  │          │                      │
          │                  │FULL      │                      │
          │                  │RESEARCH  │                      │
          │                  └────┬─────┘                      │
          │                       │                            │
          └───────────────────────┴────────────────────────────┘
                                  │
                     ┌────────────▼────────────┐
                     │    ROUND 2: Cross-      │
                     │    Pollination          │
                     │                         │
                     │ Each agent sees other   │
                     │ agents' summaries and   │
                     │ does 1-3 follow-up      │
                     │ searches                │
                     └────────────┬────────────┘
                                  │
                     ┌────────────▼────────────┐
                     │    Dashboard            │
                     │    (4 columns)          │
                     │                         │
                     │ Shows each agent's      │
                     │ complete report         │
                     └────────────┬────────────┘
                                  │
                     ┌────────────▼────────────┐
                     │    Margot (Grok 4.1)    │
                     │   FINAL SYNTHESIS       │
                     │                         │
                     │ • Reads all 4 reports   │
                     │ • Identifies consensus  │
                     │ • Notes disagreements   │
                     │ • Unified conclusions   │
                     └─────────────────────────┘
```

## Key Changes from Light Research (Part 2)

| Aspect | Light Research | Deep Research V2 |
|--------|----------------|------------------|
| Agent Roles | Specialized (Explorer, Analyst, etc.) | Independent researchers, each angle |
| Angle Assignment | Fixed roles | Margot generates dynamically |
| Research Scope | Role-specific focus | Complete research on assigned angle |
| Qualifying Questions | None | Margot asks when query is ambiguous |
| Inter-Agent Communication | None | Round 2 cross-pollination |
| Tool Access | Full access | READ-ONLY (safety) |
| System Prompt | Role-specific | Unified researcher prompt + angle |

## Models

| Agent | Model | Cost | Notes |
|-------|-------|------|-------|
| Agent 1 | `google/gemini-2.5-flash` | FREE | Fast, broad coverage |
| Agent 2 | `minimax/minimax-m2` | ~$0.003/task | Strong reasoning (230B MoE) |
| Agent 3 | `zhipu-ai/glm-4.6` | TBD | Chinese AI perspective |
| Agent 4 | `deepseek/deepseek-v3.2-exp` | ~$0.005/task | Latest experimental |
| Orchestrator | `x-ai/grok-4.1-fast` | FREE | Qualifying Qs + synthesis |

## Research Requirements

| Requirement | Value | Rationale |
|-------------|-------|-----------|
| Min searches | 5 | Ensure thorough coverage |
| Max searches | 12 | Prevent infinite loops |
| Criticism search | Required (1+) | Counterarguments when applicable |
| Source credibility | Required | Must tier each source |
| Min report words | 500 | Substantial analysis |
| Max report words | 1,500 | Focused, not verbose |

## Tool Access (READ-ONLY)

### Allowed (Read Operations)
- **Web**: `web_search`, `web_fetch`
- **Google Cloud**: All read operations (GA4 reports, GSC queries, Gmail search/read, Drive search/read, Sheets read, Calendar read)
- **Desktop Commander**: `read_file`, `list_directory`, `search_files`, `get_file_info`
- **GitHub**: `search_repos`, `search_code`, `get_file_contents`

### Blocked (Write Operations)
- Gmail: `send_message`, `reply_to_message`
- Calendar: `create_event`, `update_event`, `delete_event`
- Drive: `upload_file`, `create_folder`
- Desktop Commander: `write_file`, `create_directory`, `move_file`, `start_process`
- Sheets: `update_values`, `append_values`, `clear_range`

## Inter-Agent Cross-Pollination (Round 2)

After Round 1 completes, each agent receives summaries of what other agents found:

```
Round 1: Independent research (parallel, 60-90s)
         ↓
Summary Extraction: Margot extracts 3-5 bullet points per agent
         ↓
Round 2: Cross-reference research (parallel, 20-30s)
         - Each agent sees other 3 agents' summaries
         - Does 1-3 follow-up searches
         - Updates report with "Connections to Other Angles" section
         ↓
Final: Enhanced reports with cross-references
```

## Tickets

| Ticket | Title | Est. Time | Dependencies | Status |
|--------|-------|-----------|--------------|--------|
| **DRP3-000** | **Rename to Light Research & Prepare V2** | **3-4 hrs** | **None** | **✅ Created** |
| DRP3-001 | Orchestrator System Prompt & Angle Generation | 2 hrs | DRP3-000 | ✅ Created |
| DRP3-002 | Unified Researcher Agent | 2.5 hrs | DRP3-001 | ✅ Created |
| DRP3-003 | Read-Only Tool Access Layer | 1.5 hrs | DRP3-002 | ✅ Created |
| DRP3-004 | Research Methodology & Search Strategy | 2 hrs | DRP3-002 | ✅ Created |
| DRP3-005 | Inter-Agent Cross-Pollination (Round 2) | 2.5 hrs | DRP3-004 | ✅ Created |
| DRP3-006 | Orchestration Flow & State Management | 2 hrs | DRP3-005 | ✅ Created |
| DRP3-007 | Final Synthesis Enhancement | 1.5 hrs | DRP3-006 | ✅ Created |
| DRP3-008 | Dashboard Updates | 2 hrs | DRP3-007 | ✅ Created |
| DRP3-009 | Testing & Validation | 2 hrs | DRP3-008 | ✅ Created |

**Total Estimated Time: 21-22 hours** (~3 focused days)

### Ticket Summaries

**DRP3-000** (PREREQUISITE): Rename current "Deep Research" (Part 2) to "Light Research". Create directory structure for Deep Research V2. Update flags, routes, and UI. Keep Light Research as cost-effective middle tier.

**DRP3-001**: Create orchestrator system prompt that enables Margot to ask clarifying questions when queries are ambiguous and dynamically generate 4 distinct research angles based on topic.

**DRP3-002**: Replace specialized agents (Explorer, Analyst, Synthesizer, Specialist) with unified `ResearcherAgent` class that can be instantiated with any of the 4 models and performs complete 5-phase research on an assigned angle.

**DRP3-003**: Implement `ReadOnlyToolFilter` that restricts research agents to read-only operations (40+ allowed tools, 15+ blocked write tools) with `ToolExecutionGuard` for runtime defense-in-depth.

**DRP3-004**: Implement `SearchStrategyManager` (8 strategy categories), `InsightGenerator` (7 techniques), and `SourceAssessor` (4-tier credibility framework) to ensure thorough, well-sourced research.

**DRP3-005**: After Round 1, extract 150-word summaries from each agent's findings, share with other agents, and execute 1-3 follow-up searches to verify cross-cutting claims and identify connections.

**DRP3-006**: Main orchestration flow managing the entire research pipeline: qualifying questions, angle generation, Round 1 parallel execution, Round 2 cross-pollination, and final synthesis with proper state tracking and SSE events.

**DRP3-007**: Enhanced synthesis service that identifies consensus across agents, highlights disagreements with fair assessment, generates cross-cutting insights, and produces actionable conclusions (800-1200 words).

**DRP3-008**: Update dashboard to show assigned angles, complete agent reports (500-1500 words each), Round 2 cross-references with connection types (supports/contradicts/extends/questions), and Margot's synthesis.

**DRP3-009**: Comprehensive testing: 50+ unit tests, 5+ integration tests, 3+ E2E tests, and manual testing checklist for all scenarios (clear queries, qualifying questions, technical topics, error handling).

## Performance Targets

| Metric | Target |
|--------|--------|
| Total research time | < 180 seconds |
| Round 1 (parallel) | 60-90 seconds |
| Summary extraction | 5 seconds |
| Round 2 (parallel) | 20-30 seconds |
| Final synthesis | 15-20 seconds |
| Sources per agent | 8-15 |
| Total sources | 30-50 |
| Facts per agent | 5-12 |
| Total facts | 20-40 |

## Cost Estimates (per research query)

| Component | Model | Est. Tokens | Cost |
|-----------|-------|-------------|------|
| Orchestrator (qualify) | Grok 4.1 Fast | ~2K | $0.00 |
| Agent 1 (Round 1+2) | Gemini 2.5 Flash | ~10K | $0.00 |
| Agent 2 (Round 1+2) | MiniMax M2 | ~10K | ~$0.006 |
| Agent 3 (Round 1+2) | GLM-4.6 | ~10K | ~$0.005 |
| Agent 4 (Round 1+2) | DeepSeek V3.2 | ~10K | ~$0.005 |
| Synthesis | Grok 4.1 Fast | ~15K | $0.00 |
| **Total** | | ~57K | **~$0.016** |

## File Structure

```
margot-backend/
├── app/
│   ├── services/
│   │   ├── light_research/            # RENAMED from deep_research/ (Part 2)
│   │   │   ├── config.py
│   │   │   ├── specialized_orchestrator.py
│   │   │   ├── explorer.py
│   │   │   ├── analyst.py
│   │   │   ├── synthesizer.py
│   │   │   └── specialist.py
│   │   │
│   │   └── deep_research_v2/          # NEW (Part 3)
│   │       ├── config.py
│   │       ├── orchestrator.py
│   │       ├── state.py
│   │       ├── prompt_manager.py
│   │       ├── researcher_agent.py
│   │       ├── tool_access.py
│   │       ├── research_methodology.py
│   │       ├── search_strategy.py
│   │       ├── insight_generator.py
│   │       ├── source_assessor.py
│   │       ├── cross_pollination.py
│   │       ├── summary_extractor.py
│   │       ├── report_merger.py
│   │       └── synthesis_service.py
│   │
│   ├── routers/
│   │   ├── light_research.py          # RENAMED
│   │   └── deep_research_v2.py        # NEW
│   │
│   └── prompts/
│       ├── deep_research_orchestrator.txt  # NEW
│       └── deep_research_agent.txt         # NEW

margot-ui/
├── src/
│   ├── components/
│   │   ├── light-research/            # RENAMED
│   │   │   ├── LightResearchProgress.tsx
│   │   │   └── LightResearchDashboard.tsx
│   │   │
│   │   └── deep-research-v2/          # NEW
│   │       ├── DeepResearchV2Progress.tsx
│   │       ├── DeepResearchV2Dashboard.tsx
│   │       ├── AnglesOverview.tsx
│   │       ├── AgentReportCard.tsx
│   │       └── CrossReferenceSection.tsx
│   │
│   └── hooks/
│       ├── useLightResearch.ts        # RENAMED
│       └── useDeepResearchV2.ts       # NEW
```
