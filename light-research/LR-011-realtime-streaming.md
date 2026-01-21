# LR-011: Fix Real-Time Event Streaming

## Problem
Progress dashboard only updates at the very end of research, not during. Events appear to be batched rather than streaming in real-time.

Screenshot shows:
- "Progress: 70%" and "Merging results from all agents..."
- But report is already fully rendered below
- Dashboard never shows completion state

## Root Causes

### 1. Events not flushing immediately
Backend may be buffering SSE events instead of flushing after each emit.

### 2. Progress events emitted too infrequently
Backend only emits at phase transitions, not during subtopic research.

### 3. No "complete" event handling
Frontend doesn't transition dashboard to complete state.

## Files to Fix

### Backend: `research_agents_v2.py`
Add progress events DURING research, not just at phase boundaries:
```python
# In SubtopicResearcher.research()
async def research(self, subtopic, emit_event):
    # Emit when starting this subtopic
    await emit_event(create_event("researching", progress=X, current_subtopic=subtopic.name))
    
    # Emit after search completes
    results = await self.firecrawl.search_web(...)
    await emit_event(create_event("researching", sources_found=len(results), ...))
    
    # Emit after each scrape completes
    for url in urls:
        content = await self.firecrawl.scrape_url(url)
        await emit_event(create_event("researching", sources_found=current_count, ...))
    
    # Emit after compression
    await emit_event(create_event("researching", facts_extracted=len(facts), ...))
```

### Backend: `orchestrator_v2.py`
Emit "complete" event at the end:
```python
# After synthesis completes
state.complete(report)
await emit_event(ResearchEvent(
    phase=ResearchPhase.COMPLETE,
    progress_percent=100,
    data={
        "state": "complete",
        "sources_found": total_sources,
        "facts_extracted": total_facts,
        "report_ready": True
    }
).to_dict())
```

### Backend: SSE streaming
Ensure events flush immediately in the router:
```python
# In light_research.py router
async def event_generator():
    while True:
        event = await queue.get()
        yield f"data: {json.dumps(event)}\n\n"
        # Force flush - may need to check StreamingResponse settings
```

### Frontend: `useChat.ts`
Handle "complete" state:
```tsx
if (data.state === 'complete') {
    setLightResearchProgress(prev => ({
        ...prev,
        phase: 'complete',
        progressPercent: 100,
        // Keep final counts
    }));
}
```

### Frontend: `LightResearchProgress.tsx`
Show completion state:
```tsx
// When phase is "complete", show different UI
if (progress.phase === 'complete') {
    return (
        <div className="light-research-complete">
            <h3>Light Research Complete</h3>
            <span>Found {progress.sourcesFound} sources, extracted {progress.factsExtracted} facts</span>
        </div>
    );
}
```

## Progress Calculation
Calculate progress based on actual work done:
```python
# Planning: 0-10%
# Researching: 10-80% (distributed across subtopics)
#   - Each subtopic gets equal share: (80-10) / num_subtopics
#   - Within subtopic: search=30%, scrape=50%, compress=20%
# Synthesizing: 80-95%
# Complete: 100%

def calculate_progress(phase, subtopics_done, subtopics_total, subtopic_stage):
    if phase == "planning":
        return 5
    elif phase == "researching":
        base = 10
        per_subtopic = 70 / subtopics_total
        completed = subtopics_done * per_subtopic
        # subtopic_stage: 0.0 (start) to 1.0 (done)
        current = subtopic_stage * per_subtopic
        return int(base + completed + current)
    elif phase == "synthesizing":
        return 85
    elif phase == "complete":
        return 100
```

## Acceptance Criteria
- [ ] Progress updates incrementally during research (not just at end)
- [ ] Each subtopic completion updates the counter
- [ ] Sources/facts counts update as they're discovered
- [ ] Dashboard shows "Complete" state when research finishes
- [ ] Progress bar reaches 100% on completion
- [ ] Dashboard can be dismissed or auto-hides after completion

## Testing
1. Start research query
2. Watch progress bar - should increment smoothly
3. Watch sources/facts - should increment as each subtopic completes
4. Verify "Complete" state shows when report renders
