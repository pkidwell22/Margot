# Light Research (`margot-backend/app/services/light_research/`)

Fast, cost-effective multi-perspective research with 4 specialized subagents.

## Architecture

```
                    ┌─────────────────────────┐
                    │      Orchestrator       │
                    │     (Coordinates)       │
                    └───────────┬─────────────┘
                                │
        ┌───────────┬───────────┼───────────┬───────────┐
        │           │           │           │           │
        ▼           ▼           ▼           ▼           │
   ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐     │
   │Explorer │ │ Analyst │ │Synthesize│ │Specialist│    │
   │  Agent  │ │  Agent  │ │  Agent  │ │  Agent  │     │
   └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘     │
        │           │           │           │           │
        └───────────┴───────────┴───────────┴───────────┘
                                │
                    ┌───────────▼───────────┐
                    │    Knowledge Graph    │
                    │   + Final Synthesis   │
                    └───────────────────────┘
```

## Specialized Agents

| Agent | Role | Focus |
|-------|------|-------|
| **Explorer** | Broad Discovery | Diverse sources, wide coverage |
| **Analyst** | Fact Verification | Credibility assessment, data accuracy |
| **Synthesizer** | Pattern Recognition | Connections, contradictions |
| **Specialist** | Domain Expert | Technical depth, specialized knowledge |

## Directory Structure

```
light_research/
├── config.py                  # Agent configs, model settings
├── base_subagent.py           # Base class for all agents
├── model_client.py            # Multi-model LLM client
├── explorer.py                # Explorer agent
├── analyst.py                 # Analyst agent
├── synthesizer.py             # Synthesizer agent
├── specialist.py              # Specialist agent
├── specialized_orchestrator.py # Parallel execution coordinator
├── knowledge_graph.py         # Entity relationship graph
├── specialized_synthesis.py   # Final synthesis generation
├── orchestrator.py            # Legacy orchestrator
├── subagent.py                # Legacy subagent
├── perspective.py             # Perspective discovery
├── synthesis.py               # Legacy synthesis
├── citation.py                # Citation formatting
├── memory_integration.py      # Memory system integration
└── hybrid_sources.py          # Source provider
```

## Key Components

### Base Subagent (`base_subagent.py`)
Abstract base for all 4 agents:
- ReAct loop implementation
- Tool execution
- Progress callbacks
- Timeout handling

### Model Client (`model_client.py`)
Multi-model LLM wrapper:
- OpenRouter API integration
- Cost estimation
- Streaming support

### Specialized Orchestrator (`specialized_orchestrator.py`)
Parallel execution coordinator:
```python
async def run_research_parallel(query: str) -> OrchestrationResult:
    results = await asyncio.gather(
        run_explorer(query),
        run_analyst(query),
        run_synthesizer(query),
        run_specialist(query),
        return_exceptions=True
    )
    return OrchestrationResult(agent_results=results)
```

### Knowledge Graph (`knowledge_graph.py`)
Entity relationship tracking:
- Node deduplication by name
- Relationship inference
- Export to Mermaid/Cytoscape

### Specialized Synthesis (`specialized_synthesis.py`)
Final synthesis generation:
- Combines all agent findings
- Structured JSON output
- Citation formatting

## Research Flow

1. **Query received** - User submits research query
2. **Parallel execution** - All 4 agents run simultaneously
3. **Source discovery** - Each agent searches independently
4. **Fact extraction** - Extract key findings
5. **Knowledge graph** - Build entity relationships
6. **Synthesis** - Generate unified report

## Configuration (`config.py`)

```python
LIGHT_RESEARCH_CONFIG = {
    "name": "Light Research",
    "description": "Fast 4-agent parallel research",
    "max_total_time_seconds": 60,
    "per_agent_timeout_seconds": 45,
    "min_searches": 2,
    "max_searches": 4,
}
```

## SSE Events

| Event | Description |
|-------|-------------|
| `light_research_started` | Research began |
| `agent_started` | Agent began work |
| `search_complete` | Search finished |
| `source_found` | Source discovered |
| `fact_extracted` | Fact found |
| `agent_complete` | Agent finished |
| `synthesis_started` | Synthesis began |
| `research_complete` | All done |

## Estimated Performance

- **Time**: ~30 seconds
- **Cost**: ~$0.01 per query
- **Searches**: 8-16 total (2-4 per agent)
- **Sources**: 16-32 assessed

## Comparison with Deep Research V2

| Feature | Light Research | Deep Research V2 |
|---------|---------------|------------------|
| Time | ~30 seconds | ~2-3 minutes |
| Cost | ~$0.01 | ~$0.02 (FREE) |
| Searches | 8-16 | 20-48 |
| Cross-pollination | No | Yes |
| Qualifying questions | No | Yes |
| Source credibility | Basic | 4-tier system |
