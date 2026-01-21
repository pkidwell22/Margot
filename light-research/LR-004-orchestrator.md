# LR-004: Fix Orchestrator Signature in orchestrator.py

## Problem
1. Model names are outdated
2. Signature doesn't match production router expectations
3. Service instantiation inside breaks testability

## Fix 1: Model Names (line ~36)

### Current
```python
planner_model: str = "x-ai/grok-3-fast"
researcher_model: str = "x-ai/grok-3-fast"
synthesis_model: str = "x-ai/grok-3-fast"
```

### Required
```python
planner_model: str = "x-ai/grok-4.1-fast"
researcher_model: str = "x-ai/grok-4.1-fast"
synthesis_model: str = "x-ai/grok-4.1-fast"
```

## Fix 2: Orchestrator Signature

Keep services as parameters (for testability), but add user_id/connection_id/emit_event:

### Current
```python
class LightResearchOrchestrator:
    def __init__(
        self,
        llm_service,
        firecrawl_service,
        config: Optional[LightResearchConfig] = None
    ):
```

### Required
```python
class LightResearchOrchestrator:
    def __init__(
        self,
        user_id: str,
        connection_id: Optional[str] = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
        llm_service = None,
        firecrawl_service = None,
        config: Optional[LightResearchConfig] = None
    ):
        self.user_id = user_id
        self.connection_id = connection_id
        self.emit_event = emit_event
        self.config = config or LightResearchConfig()
        
        # Use provided services or create defaults
        if llm_service is None:
            from app.services.llm_service import LLMService
            llm_service = LLMService()
        if firecrawl_service is None:
            from app.services.firecrawl_service import FirecrawlService
            firecrawl_service = FirecrawlService()
            
        self.llm = llm_service
        self.firecrawl = firecrawl_service
        
        # Initialize pipeline components
        self.coordinator = create_research_coordinator(
            self.llm,
            self.firecrawl,
            self.config.to_research_config()
        )
        self.synthesizer = create_synthesizer(
            self.llm,
            self.config.to_synthesis_config()
        )
```

## Fix 3: Add run_parallel Method

Production router calls `orchestrator.run_parallel(query)`:

```python
async def run_parallel(self, query: str) -> OrchestrationResult:
    """
    Main entry point matching production interface.
    Returns OrchestrationResult for router compatibility.
    """
    from .models import OrchestrationResult
    
    state = ResearchState(query=query)
    
    # Track cumulative stats for events
    cumulative_sources = 0
    cumulative_facts = 0
    
    # Wrapper to emit events via callback and track stats
    async def emit_and_track(event: ResearchEvent):
        nonlocal cumulative_sources, cumulative_facts
        
        # Update cumulative counters from event data
        if "sources_found" in event.data:
            cumulative_sources += event.data.get("sources_found", 0)
        if "facts_extracted" in event.data:
            cumulative_facts += event.data.get("facts_extracted", 0)
        
        # Ensure counters are in event data
        event.data["sources_found"] = cumulative_sources
        event.data["facts_extracted"] = cumulative_facts
        
        if self.emit_event:
            await self.emit_event(event.to_dict())
    
    # Run planning and research
    findings = await self.coordinator.plan_and_research(
        query=query,
        state=state,
        emit_event=emit_and_track
    )
    
    # Synthesize
    final_report = await self.synthesizer.synthesize(
        findings, query, state, emit_and_track
    )
    
    state.complete(final_report)
    
    return OrchestrationResult(
        findings=findings,
        report=final_report,
        state=state
    )
```

## Test
```python
# With mocks (for testing)
orchestrator = LightResearchOrchestrator(
    user_id="test-user",
    connection_id="test-conn",
    emit_event=mock_emit,
    llm_service=mock_llm,
    firecrawl_service=mock_firecrawl
)

# Production (services auto-created)
orchestrator = LightResearchOrchestrator(
    user_id="real-user",
    connection_id="conn-123",
    emit_event=event_queue.put
)

result = await orchestrator.run_parallel("AI agents 2025")
assert isinstance(result, OrchestrationResult)
assert result.report is not None
```
