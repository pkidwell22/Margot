# LR-007: Update README.md

## Problem
README shows old orchestrator signature and custom event types.

## Changes

### Update Usage section

#### Current
```python
from light_research import LightResearchOrchestrator, LightResearchConfig

# Initialize
config = LightResearchConfig()
orchestrator = LightResearchOrchestrator(
    llm_service=llm_service,
    firecrawl_service=firecrawl_service,
    config=config
)

# Streaming (for SSE)
async for event in orchestrator.research("What are AI coding agents in 2025?"):
    data = json.loads(event.replace("data: ", ""))
    print(f"[{data['phase']}] {data['type']}: {data.get('data', {})}")
```

#### Required
```python
from light_research import LightResearchOrchestrator, LightResearchConfig, OrchestrationResult

# Initialize with production signature
async def my_emit_event(event: dict):
    print(f"[{event['data']['state']}] {event['data']['progress_percent']}%")

orchestrator = LightResearchOrchestrator(
    user_id="user-123",
    connection_id="conn-456",  # Optional
    emit_event=my_emit_event,  # Optional - receives dict events
)

# Run research (returns OrchestrationResult)
result = await orchestrator.run_parallel("What are AI coding agents in 2025?")
print(f"Found {len(result.all_sources)} sources, {len(result.all_facts)} facts")
print(result.report.to_markdown())
```

### Update SSE Events section

#### Current
```
research_started    → Query received
planning_started    → Decomposing query
planning_complete   → Subtopics identified
...
```

#### Required
```
All events are type "research_progress" with data containing:
- state: "exploring" | "generating_report" | "complete" | "error"
- progress_percent: 0-100
- sources_found: cumulative count
- facts_extracted: cumulative count
- message: human-readable status
- event_type: original event name (for debugging)
```

### Update Configuration section

#### Current
```python
planner_model: str = "x-ai/grok-3-fast"
```

#### Required
```python
planner_model: str = "x-ai/grok-4.1-fast"
```

## Dependencies
- Implement after LR-001 through LR-006 (reflects all changes)
