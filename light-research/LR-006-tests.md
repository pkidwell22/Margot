# LR-006: Update Integration Tests

## Problem
Tests need to use new orchestrator signature and verify event format.

## Changes

### Update orchestrator instantiation

#### Current
```python
orchestrator = LightResearchOrchestrator(
    llm_service=mock_llm,
    firecrawl_service=mock_firecrawl
)
```

#### Required
```python
orchestrator = LightResearchOrchestrator(
    user_id="test-user",
    connection_id="test-connection",
    emit_event=mock_emit_event,
    llm_service=mock_llm,
    firecrawl_service=mock_firecrawl
)
```

### Update Firecrawl mocks

#### Current
```python
mock_firecrawl.search.return_value = {...}
mock_firecrawl.scrape.return_value = {...}
```

#### Required
```python
mock_firecrawl.search_web.return_value = {
    "success": True,
    "results": [{"url": "https://example.com", "title": "Test"}],
    "query": "test query"
}
mock_firecrawl.scrape_url.return_value = {
    "success": True,
    "title": "Test Page",
    "markdown": "# Test content",
    "url": "https://example.com"
}
```

### Add event schema test

```python
async def test_event_schema():
    """Verify events match production format (dict with research_progress type)"""
    events = []
    
    async def collect_event(event: dict):
        events.append(event)
    
    orchestrator = LightResearchOrchestrator(
        user_id="test",
        emit_event=collect_event,
        llm_service=mock_llm,
        firecrawl_service=mock_firecrawl
    )
    
    result = await orchestrator.run_parallel("test query")
    
    # All events should be dicts with research_progress type
    for event in events:
        assert isinstance(event, dict)
        assert event.get("type") == "research_progress"
        assert "data" in event
        assert "state" in event["data"]
        assert "progress_percent" in event["data"]
        assert "sources_found" in event["data"]
        assert "facts_extracted" in event["data"]
```

### Add OrchestrationResult test

```python
async def test_orchestration_result():
    """Verify run_parallel returns OrchestrationResult"""
    from light_research import OrchestrationResult
    
    orchestrator = LightResearchOrchestrator(
        user_id="test",
        llm_service=mock_llm,
        firecrawl_service=mock_firecrawl
    )
    
    result = await orchestrator.run_parallel("test query")
    
    assert isinstance(result, OrchestrationResult)
    assert result.report is not None
    assert isinstance(result.findings, list)
    assert result.success_count >= 0
    assert isinstance(result.all_sources, list)
    assert isinstance(result.all_facts, list)
```

### Add citation test

```python
def test_citation_replacement():
    """Verify [10] isn't corrupted when replacing [1]"""
    text = "See [1] and [10] for details"
    source_map = {1: 5, 10: 15}
    
    for local, global_idx in sorted(source_map.items(), reverse=True):
        text = text.replace(f"[{local}]", f"[{global_idx}]")
    
    assert text == "See [5] and [15] for details"
    assert "[50]" not in text  # Would happen with wrong order
```

## Run Tests
```bash
cd /Users/user/Projects/Margot/margot/light-research
python -m pytest test_integration.py -v
```

## Dependencies
- Implement after LR-001 through LR-005
