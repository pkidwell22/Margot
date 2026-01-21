# Light Research V2

A task-based multi-agent research system that decomposes queries into subtopics, researches them in parallel, and synthesizes findings into comprehensive reports.

## Features

- **Query Decomposition**: Automatically breaks down research queries into 2-4 focused subtopics
- **Parallel Research**: Researches subtopics concurrently for faster results
- **Web Search & Scraping**: Uses Firecrawl for web search and content extraction
- **Citation Management**: Proper citation tracking with reverse-order replacement to prevent corruption
- **Progress Events**: Real-time progress updates via callback with production-compatible format
- **Comprehensive Reports**: Generates structured reports with executive summary, key findings, and sources

## Installation

The Light Research V2 package is part of the Margot project. Ensure you have the required dependencies:

```bash
# From margot-backend directory
pip install -r requirements.txt
```

## Quick Start

```python
from light_research import LightResearchOrchestrator, OrchestrationResult

# Initialize with progress callback
async def handle_event(event: dict):
    state = event['data']['state']
    progress = event['data']['progress_percent']
    sources = event['data']['sources_found']
    facts = event['data']['facts_extracted']
    print(f"[{state}] {progress}% - {sources} sources, {facts} facts")

orchestrator = LightResearchOrchestrator(
    user_id="user-123",
    connection_id="conn-456",  # Optional
    emit_event=handle_event,   # Optional - receives dict events
)

# Run research
result = await orchestrator.run_parallel("What are AI coding agents in 2025?")

# Access results
print(f"Found {len(result.all_sources)} sources, {len(result.all_facts)} facts")
print(result.report.to_markdown())
```

## API Reference

### LightResearchOrchestrator

Main entry point for research operations.

```python
class LightResearchOrchestrator:
    def __init__(
        self,
        user_id: str,
        connection_id: Optional[str] = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
        llm_service = None,
        firecrawl_service = None,
        config: Optional[LightResearchConfig] = None,
    ):
        """
        Args:
            user_id: User identifier (required)
            connection_id: Optional session/connection ID
            emit_event: Optional callback for progress events (receives dict)
            llm_service: Optional LLM service (auto-created if not provided)
            firecrawl_service: Optional Firecrawl service (auto-created if not provided)
            config: Optional pipeline configuration
        """
```

### run_parallel()

```python
async def run_parallel(self, query: str) -> OrchestrationResult:
    """
    Execute the full research pipeline.

    Args:
        query: Research query string

    Returns:
        OrchestrationResult with findings, report, and state
    """
```

### OrchestrationResult

```python
@dataclass
class OrchestrationResult:
    findings: List[SubtopicFindings]  # Research findings per subtopic
    report: Optional[FinalReport]      # Synthesized final report
    state: Optional[ResearchState]     # Pipeline state

    @property
    def success_count(self) -> int:    # Subtopics with findings
    @property
    def all_sources(self) -> List[Source]:  # All sources aggregated
    @property
    def all_facts(self) -> List[str]:       # All facts aggregated
    @property
    def total_time(self) -> float:          # Duration in seconds
```

## Event Format

All events are emitted as dicts with type `"research_progress"`:

```python
{
    "type": "research_progress",
    "data": {
        "state": "exploring" | "generating_report" | "complete" | "error",
        "progress_percent": 0-100,
        "sources_found": int,      # Cumulative count
        "facts_extracted": int,    # Cumulative count
        "message": str,            # Human-readable status
        "event_type": str,         # Original event name (for debugging)
        "phase": str,              # Internal phase
        "timestamp": str,          # ISO timestamp
        ...                        # Additional event-specific data
    }
}
```

### Event Types

| Event Type | State | Description |
|------------|-------|-------------|
| `planning_started` | exploring | Query analysis begun |
| `planning_complete` | exploring | Subtopics identified |
| `subtopic_started` | exploring | Researching a subtopic |
| `subtopic_complete` | exploring | Subtopic research done |
| `synthesis_started` | generating_report | Report generation begun |
| `research_complete` | complete | Full pipeline complete |
| `error` | error | Pipeline error occurred |

## Configuration

```python
from light_research import LightResearchConfig

config = LightResearchConfig(
    # Model settings (Grok 4.1 Fast)
    planner_model="x-ai/grok-4.1-fast",
    researcher_model="x-ai/grok-4.1-fast",
    synthesis_model="x-ai/grok-4.1-fast",

    # Planning
    max_subtopics=4,
    min_subtopics=2,

    # Research
    search_results_per_subtopic=5,
    max_urls_to_scrape=3,
    max_content_length=8000,
    max_facts_per_subtopic=8,
    max_concurrent_researchers=4,

    # Synthesis
    max_key_findings=7,
    max_sections=5,
    include_methodology=True,
    include_limitations=True,

    # Timeouts
    search_timeout=30.0,
    scrape_timeout=30.0,
    llm_timeout=60.0,
)

orchestrator = LightResearchOrchestrator(
    user_id="user-123",
    config=config,
)
```

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    LightResearchOrchestrator                     │
│  (user_id, connection_id, emit_event, llm, firecrawl, config)   │
└───────────────────────┬─────────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────────┐
│                    ResearchCoordinator                           │
│  Orchestrates planning and parallel research                     │
└───────────────────────┬─────────────────────────────────────────┘
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
┌───────────────┐ ┌───────────────┐ ┌───────────────┐
│ResearchPlanner│ │SubtopicResearcher│ │SubtopicResearcher│ ...
│ (decompose)   │ │   (parallel)   │ │   (parallel)   │
└───────────────┘ └───────────────┘ └───────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────────┐
│                    ReportSynthesizer                             │
│  Merges findings, builds citations, generates report             │
└─────────────────────────────────────────────────────────────────┘
```

## Testing

Run the integration tests:

```bash
cd /Users/user/Projects/Margot/margot/light-research
python -m pytest test_integration.py -v
```

### Manual Test

```python
import asyncio
from light_research import LightResearchOrchestrator, OrchestrationResult

async def test():
    events = []

    async def collect(e):
        events.append(e)
        print(f"[{e['data']['state']}] {e['data']['progress_percent']}%")

    orch = LightResearchOrchestrator(user_id="test", emit_event=collect)
    result = await orch.run_parallel("AI agents 2025")

    assert isinstance(result, OrchestrationResult)
    assert all(e["type"] == "research_progress" for e in events)
    print(f"Success: {len(result.all_sources)} sources, {result.total_time:.1f}s")

asyncio.run(test())
```

## Dependencies

- `openai` - For OpenRouter API access
- `pytest` / `pytest-asyncio` - For testing
- Margot services:
  - `app.services.llm_service.LLMService`
  - `app.services.firecrawl_service.FirecrawlService`

## Version History

### 2.0.0 (Current)
- Task-based architecture with subtopic decomposition
- Production-compatible event format (dict with `research_progress` type)
- Proper citation replacement (reverse order)
- Correct Firecrawl method signatures (`search_web`, `scrape_url`)
- Updated model names (`x-ai/grok-4.1-fast`)
- New orchestrator signature (`user_id`, `emit_event`, etc.)
- `OrchestrationResult` return type for router compatibility
