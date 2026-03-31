# Research Runtimes

## Purpose

This document maps the two active research tiers — Light Research and Deep Research V2 — covering their architecture, data flow, API surface, and client integration.

## Canonical Backend Files

### Light Research

- `margot-backend/app/routers/light_research.py` — SSE-streaming research API
- `margot-backend/app/services/light_research/orchestrator_v2.py` — `LightResearchOrchestrator`: query decomposition, parallel research, synthesis
- `margot-backend/app/services/light_research/models_v2.py` — data models (`ResearchPhase`, `Subtopic`, `FinalReport`, etc.)
- `margot-backend/app/services/light_research/research_agents_v2.py` — `ResearchCoordinator`: parallel per-subtopic research agents
- `margot-backend/app/services/light_research/synthesis_v2.py` — `ReportSynthesizer`: aggregation and report generation

### Deep Research V2

- `margot-backend/app/routers/deep_research_v2.py` — SSE-streaming research API with qualifying questions
- `margot-backend/app/services/deep_research_v2/main_orchestrator.py` — `MainOrchestrator`: multi-phase research coordination
- `margot-backend/app/services/deep_research_v2/models.py` — data models (`ResearchPhase`, `AngleAssignment`, `ResearchReport`, `DeepResearchState`, etc.)
- `margot-backend/app/services/deep_research_v2/researcher_agent.py` — per-agent 5-phase research methodology
- `margot-backend/app/services/deep_research_v2/cross_pollination.py` — Round 2 cross-agent connection discovery
- `margot-backend/app/services/deep_research_v2/synthesis_service.py` — `SynthesisService`: multi-agent report merging
- `margot-backend/app/services/deep_research_v2/worker_service.py` — background task distribution
- `margot-backend/app/services/deep_research_v2/tool_access.py` — web search and Firecrawl content scraping integration
- `margot-backend/app/services/deep_research_v2/config.py` — model assignments, round 2 config, worker config

## Light Research

### Profile

- Cost: ~$0.01 per query
- Latency: 10–30 seconds
- Subtopics: 2–4 parallel research threads
- Model: Grok-4.1-fast (configurable per phase)

### Active Flow

1. `POST /api/light-research/start` → research_id returned
2. client opens SSE via `GET /api/light-research/stream/{research_id}`
3. orchestrator decomposes query into 2–4 subtopics
4. parallel research agents execute web search + content scraping per subtopic (max 4 concurrent, 8 search results each, up to 5 URLs scraped)
5. `ReportSynthesizer` aggregates findings into `FinalReport` with executive summary, sections, citations, methodology, limitations
6. events streamed throughout: `planning` → `researching` (per subtopic) → `synthesizing` → `complete`
7. client can fetch final report via `GET /api/light-research/report/{research_id}`

### API Surface

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/api/light-research/start` | start research (query, user_id, options) |
| GET | `/api/light-research/stream/{id}` | SSE event stream |
| GET | `/api/light-research/status/{id}` | current status snapshot |
| GET | `/api/light-research/report/{id}` | final report |

## Deep Research V2

### Profile

- Cost: ~$0.50–2.00 per query
- Latency: 2–5 minutes
- Agents: 4 independent researchers with distinct angles
- Rounds: 2 (initial research + cross-pollination)

### Active Flow

1. `POST /api/deep-research-v2/start` → either `status="qualifying"` with clarification questions, or `status="started"` with angles
2. if qualifying: user answers questions via `POST /api/deep-research-v2/continue`
3. client opens SSE via `GET /api/deep-research-v2/stream/{research_id}`
4. **ANGLE_GENERATION**: 4 research angles generated, each with title, description, key questions, and suggested search types
5. **ROUND 1**: 4 agents research in parallel, each following a 5-phase methodology:
   - Phase 1: Initialization with angle assignment
   - Phase 2: Broad discovery searches
   - Phase 3: Deep dive on promising sources
   - Phase 4: Seek criticism and counterarguments
   - Phase 5: Verification of findings
6. **SUMMARY_EXTRACTION**: per-agent summaries extracted
7. **ROUND 2**: cross-pollination — agents search for connections to other agents' findings, producing `CrossReference` entries (supports, contradicts, extends, questions)
8. **SYNTHESIS**: `SynthesisService` merges 4 agent reports into unified output with deduplicated insights, cross-references, credibility assessment
9. client fetches final report via `GET /api/deep-research-v2/report/{research_id}`

### API Surface

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/api/deep-research-v2/start` | start research (query, user_id, skip_clarification) |
| POST | `/api/deep-research-v2/continue` | answer qualifying questions |
| GET | `/api/deep-research-v2/stream/{id}` | SSE event stream |
| GET | `/api/deep-research-v2/status/{id}` | status snapshot with progress % and agent states |
| GET | `/api/deep-research-v2/report/{id}` | final multi-agent report |

### Source Credibility

Deep Research V2 assigns credibility tiers (1 = highest, 4 = lowest) during research. These propagate through to the final synthesis and are visible in client UIs.

## Session Management

Both research tiers use `InMemorySessionStore` for session state:

- TTL: configurable via `runtime_registry_ttl_hours` (default 1 hour)
- max entries: configurable via `runtime_registry_max_entries`
- maintenance: `prune_expired_entries()` + `enforce_max_entries()` run periodically
- Deep Research V2 also uses `InMemoryEventBufferStore` to buffer SSE events for clients that disconnect and reconnect

## Client Surfaces

### Desktop / Web

- `margot-ui/src/hooks/useDeepResearchV2.ts` — state management, SSE connection with auto-reconnect, timer tracking
- `margot-ui/src/components/research/v2/DeepResearchV2Dashboard.tsx` — query input, phase progress, clarification Q&A, angles overview, agent reports, synthesis
- `margot-ui/src/components/research/v2/AnglesOverview.tsx` — 4 research angles with descriptions and key questions
- `margot-ui/src/components/research/v2/AgentReportCard.tsx` — per-agent findings, sources, credibility, gaps
- `margot-ui/src/components/research/v2/SynthesisSection.tsx` — executive summary, key insights, cross-references, downloadable report

### iOS

Research is accessible through the main chat interface. No dedicated iOS research dashboard exists — results render inline in the conversation.

## Important Invariants

- qualifying questions in Deep Research V2 are optional; `skip_clarification=true` bypasses them
- Round 2 cross-pollination requires completed Round 1 agent summaries — it cannot run if agents errored
- both research tiers depend on web search + Firecrawl for content scraping
- research sessions are in-memory only; they do not survive backend restarts
- SSE events use `to_sse()` formatting; client-side EventSource handles reconnection

## Gotchas

- session auto-pruning after 1 hour means late report fetches will 404
- individual Deep Research agents have configurable timeouts; if exceeded, the agent is marked ERROR but research continues with remaining agents
- Firecrawl availability affects content quality — if down, research degrades to search-snippet-only analysis
- Deep Research can consume significant tokens across 4 agents; cost is model-dependent
- SSE disconnect/reconnect: Deep Research V2 buffers events in `InMemoryEventBufferStore`; Light Research does not buffer

## Active vs Compatibility

### Active

- `margot-backend/app/routers/light_research.py`
- `margot-backend/app/services/light_research/`
- `margot-backend/app/routers/deep_research_v2.py`
- `margot-backend/app/services/deep_research_v2/`

### Legacy

- `margot-backend/app/routers/specialized_research.py` — legacy research routes, still mounted but not the preferred surface
- `margot-backend/app/services/deep_research/` — legacy deep research package

Do not build new work against legacy paths.
