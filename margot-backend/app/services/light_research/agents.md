# Light Research (`margot-backend/app/services/light_research/`)

> **Note**: The v1 multi-agent files (orchestrator, subagent, perspective, synthesis, citation,
> memory_integration, hybrid_sources, config, base_subagent, model_client, explorer, analyst,
> synthesizer, specialist, specialized_orchestrator, specialized_synthesis, knowledge_graph)
> were removed in CLEANUP-01. This module now contains only v2 code.

Fast, cost-effective research (~$0.01 per query) using a planning → parallel subtopic research → synthesis pipeline.

## Architecture (v2)

```
                    ┌──────────────────────────┐
                    │   LightResearchOrchestrator  │
                    │   (orchestrator_v2.py)    │
                    └───────────┬──────────────┘
                                │
                    ┌───────────▼──────────────┐
                    │   ResearchCoordinator     │
                    │  (research_agents_v2.py)  │
                    └───────────┬──────────────┘
                                │
               ┌────────────────┼────────────────┐
               ▼                ▼                ▼
        ┌────────────┐  ┌────────────┐   ┌────────────┐
        │ Subtopic 1 │  │ Subtopic 2 │   │ Subtopic N │
        │ (parallel) │  │ (parallel) │   │ (parallel) │
        └────────────┘  └────────────┘   └────────────┘
                                │
                    ┌───────────▼──────────────┐
                    │   ReportSynthesizer       │
                    │   (synthesis_v2.py)       │
                    └──────────────────────────┘
```

## Directory Structure

```
light_research/
├── __init__.py            # Re-exports v2 public API
├── orchestrator_v2.py     # Entry point, config, orchestration
├── models_v2.py           # Data models, events, state
├── research_agents_v2.py  # Planner, subtopic researcher, coordinator
├── synthesis_v2.py        # Final report synthesis
└── agents.md              # This file
```

## Key Components

### Orchestrator (`orchestrator_v2.py`)
- `LightResearchOrchestrator` — main entry point
- `LightResearchConfig` — timeout, model, and budget settings
- `create_light_research()` — factory function

### Models (`models_v2.py`)
- `ResearchState`, `ResearchEvent` — SSE streaming state
- `ResearchPlan`, `Subtopic`, `Source`, `SubtopicFindings` — data models
- `FinalReport`, `Citation`, `OrchestrationResult` — output types
- Event factory functions for SSE streaming

### Research Agents (`research_agents_v2.py`)
- `ResearchPlanner` — decomposes query into subtopics
- `SubtopicResearcher` — searches and compresses per subtopic
- `ResearchCoordinator` — runs subtopics in parallel
- `ResearchConfig` — per-agent settings

### Synthesis (`synthesis_v2.py`)
- `ReportSynthesizer` — generates final markdown report with citations
- `SynthesisConfig` — model and token settings

## SSE Events

| Event | Description |
|-------|-------------|
| `planning_started` | Query decomposition began |
| `planning_complete` | Subtopics identified |
| `subtopic_started` | Subtopic research began |
| `subtopic_search_complete` | Search results received |
| `subtopic_scrape_complete` | Page content scraped |
| `subtopic_compress_complete` | Content compressed |
| `subtopic_complete` | Subtopic research done |
| `synthesis_started` | Report generation began |
| `research_complete` | Final report ready |

## Estimated Performance

- **Time**: ~30 seconds
- **Cost**: ~$0.01 per query
