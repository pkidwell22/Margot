# Deep Research V2 (`margot-backend/app/services/deep_research_v2/`)

Premium tier research system with 4 independent researchers, qualifying questions, and cross-pollination.

## Architecture

```
                    ┌─────────────────────────┐
                    │   Main Orchestrator     │
                    │   (Grok 4.1 Fast)       │
                    └───────────┬─────────────┘
                                │
           ┌────────────────────┼────────────────────┐
           │                    │                    │
           ▼                    ▼                    ▼
    ┌─────────────┐      ┌─────────────┐      ┌─────────────┐
    │   Phase 1   │      │   Phase 2   │      │   Phase 3   │
    │  Qualifying │  →   │  Round 1    │  →   │  Round 2    │
    │  Questions  │      │  Research   │      │ Cross-Poll  │
    └─────────────┘      └─────────────┘      └─────────────┘
                                │                    │
                                ▼                    ▼
                         ┌─────────────┐      ┌─────────────┐
                         │ 4 Parallel  │      │  Synthesis  │
                         │ Researchers │      │   (Grok)    │
                         └─────────────┘      └─────────────┘
```

## Agent Configuration

All 4 researchers use **Grok 4.1 Fast** (FREE via OpenRouter):

| Agent | Name | Focus |
|-------|------|-------|
| `agent_1` | Researcher Alpha | Balanced research with strong reasoning |
| `agent_2` | Researcher Beta | Fast iteration with broad coverage |
| `agent_3` | Researcher Gamma | Efficient analysis with strong reasoning |
| `agent_4` | Researcher Delta | Fast comprehensive analysis |

## Directory Structure

```
deep_research_v2/
├── config.py              # Agent configs, timeouts, model settings
├── models.py              # Pydantic models (events, reports, etc.)
├── main_orchestrator.py   # Entry point, phase coordination
├── orchestrator.py        # Angle generation, clarification detection
├── prompt_manager.py      # Prompt loading and formatting
├── researcher_agent.py    # Individual researcher implementation
├── tool_access.py         # Read-only tool filtering
├── search_strategy.py     # Search query generation
├── source_assessor.py     # Source credibility assessment
├── insight_generator.py   # Insight technique prompts
├── phase_executor.py      # Research phase management
├── cross_pollination.py   # Round 2 cross-reference handling
├── summary_extractor.py   # Report summarization
├── report_merger.py       # Multi-report merging
└── synthesis_service.py   # Final synthesis generation
```

## Key Components

### Main Orchestrator (`main_orchestrator.py`)
Entry point for research sessions:
- Session management
- Phase coordination
- SSE event emission
- Error handling

### Researcher Agent (`researcher_agent.py`)
Individual researcher implementation:
- ReAct loop (Reason → Act → Observe)
- Tool execution via Firecrawl
- Finding extraction
- Report generation

### Tool Access (`tool_access.py`)
Read-only tool filtering:
```python
ALLOWED_TOOLS = ["web_search", "scrape_url"]
BLOCKED_TOOLS = ["write_file", "execute_command", "gmail_send", ...]
```

### Source Assessor (`source_assessor.py`)
4-tier credibility system:
| Tier | Name | Weight | Examples |
|------|------|--------|----------|
| 1 | Primary/Official | 1.0 | Official docs, research papers |
| 2 | Expert/Reputable | 0.8 | Technical blogs, industry reports |
| 3 | Community/Secondary | 0.5 | Forums, social media |
| 4 | Unreliable/Unknown | 0.2 | Unknown sources, suspected bias |

### Cross-Pollination (`cross_pollination.py`)
Round 2 enhancement:
- Agents receive summaries from other agents
- Identify gaps and contradictions
- Additional targeted searches
- Cross-reference findings

### Synthesis Service (`synthesis_service.py`)
Final report generation:
- Consensus identification
- Conflict resolution
- Citation formatting
- Executive summary

## Research Flow

1. **Query Analysis** - Detect ambiguity, generate qualifying questions
2. **Angle Generation** - Create 4 unique research angles
3. **Round 1** - Parallel research (5-12 searches each)
4. **Round 2** - Cross-pollination (3 additional searches each)
5. **Synthesis** - Merge reports, resolve conflicts, generate final output

## Configuration (`config.py`)

```python
DEEP_RESEARCH_V2_CONFIG = {
    "max_total_time_seconds": 360,      # 6 minutes max
    "per_agent_timeout_seconds": 180,   # 3 min per agent
    "min_searches": 5,
    "max_searches": 12,
    "require_criticism_search": True,
    "require_source_credibility": True,
    "min_report_words": 500,
    "max_report_words": 1500,
}
```

## SSE Events

Events streamed to frontend during research:

| Event | Description |
|-------|-------------|
| `deep_v2_qualifying` | Qualifying phase started |
| `deep_v2_angles_generated` | Research angles created |
| `deep_v2_round1_started` | Round 1 research beginning |
| `deep_v2_agent_started` | Agent began researching |
| `deep_v2_agent_search` | Agent performed a search |
| `deep_v2_agent_source` | Agent found a source |
| `deep_v2_agent_fact` | Agent extracted a finding |
| `deep_v2_agent_complete` | Agent finished Round 1 |
| `deep_v2_round1_complete` | All agents finished Round 1 |
| `deep_v2_summaries_extracted` | Summaries ready for cross-pollination |
| `deep_v2_round2_started` | Cross-pollination starting |
| `deep_v2_round2_agent_started` | Agent started Round 2 |
| `deep_v2_round2_agent_complete` | Agent finished Round 2 |
| `deep_v2_round2_complete` | Cross-pollination complete |
| `deep_v2_synthesizing` | Final synthesis in progress |
| `deep_v2_complete` | Research complete |
| `deep_v2_error` | Error occurred |

### `deep_v2_complete` Payload

```json
{
  "type": "deep_v2_complete",
  "research_id": "uuid",
  "total_time_seconds": 180.5,
  "total_sources": 35,
  "total_findings": 12,
  "synthesis": "Final synthesis text...",
  "consensus_points": ["..."],
  "disagreements": ["..."],
  "key_insights": ["..."],
  "agent_reports": {
    "agent_1": {
      "agent_id": "agent_1",
      "model": "x-ai/grok-4.1-fast",
      "angle_title": "Research Angle",
      "status": "complete",
      "report": "Full markdown report...",
      "word_count": 1024,
      "searches_completed": 8,
      "sources_found": 12
    }
  }
}
```

## Estimated Performance

- **Time**: 2-3 minutes
- **Cost**: ~$0.02 per query (FREE with Grok 4.1 Fast)
- **Searches**: 20-48 total (5-12 per agent)
- **Sources**: 40-80 assessed
