# LR-010: Fix Frontend Event State Updates

## Problem
Light Research V2 completes successfully and generates reports, but the progress dashboard doesn't update:
- Shows "Researching 0 subtopics" even after completion
- Shows "0 sources, 0 facts" despite report having citations
- Shows "Progress: 0%" even when done

The backend sends events, but the frontend state isn't updating.

## Files to Investigate
1. `margot-ui/src/hooks/useChat.ts` - Event handler for `research_progress`
2. `margot-ui/src/components/LightResearchProgress.tsx` - Dashboard component

## Likely Issues

### 1. Event field mapping mismatch
Backend V2 sends:
```json
{
  "type": "research_progress",
  "data": {
    "state": "researching",
    "progress_percent": 45,
    "sources_found": 12,
    "facts_extracted": 34,
    "subtopics": [...],
    "current_subtopic": "Market trends"
  }
}
```

Frontend might be looking for different field names (camelCase vs snake_case).

### 2. State not being set
Check if `setLightResearchProgress()` is actually being called when events arrive.

### 3. Subtopics array not populated
Backend might not be sending `subtopics` array, or frontend isn't reading it correctly.

## Debug Steps

### 1. Add console logging in useChat.ts
```tsx
// In the SSE event handler
if (event.type === 'research_progress') {
  console.log('[LIGHT_RESEARCH] Event received:', event.data);
  // ... existing code
}
```

### 2. Check backend event emission
In `orchestrator_v2.py`, verify `emit_event` is being called with correct data:
```python
logger.info(f"[ORCHESTRATOR] Emitting event: {event.to_dict()}")
```

### 3. Verify field mapping in useChat.ts
Ensure snake_case from backend maps to camelCase in frontend:
```tsx
setLightResearchProgress({
  isActive: true,
  phase: data.state,  // not data.phase
  progressPercent: data.progress_percent,  // not data.progressPercent
  sourcesFound: data.sources_found,  // not data.sourcesFound
  factsExtracted: data.facts_extracted,
  subtopics: data.subtopics || [],
  currentSubtopic: data.current_subtopic,
});
```

## Fix Implementation

### 1. Update useChat.ts event handler
Ensure proper field mapping from snake_case backend to camelCase frontend.

### 2. Add subtopics to backend events
In `research_agents_v2.py`, ensure events include subtopic progress:
```python
event_data = {
    "state": "researching",
    "progress_percent": progress,
    "sources_found": total_sources,
    "facts_extracted": total_facts,
    "subtopics": [
        {"name": s.name, "status": s.status, "sources": s.sources, "facts": s.facts}
        for s in subtopics
    ],
    "current_subtopic": current.name if current else None,
}
```

### 3. Update dashboard to show completion state
When `state === "complete"`, update UI to reflect final totals.

## Acceptance Criteria
- [ ] Dashboard shows correct subtopic count during research
- [ ] Sources and facts counters increment as research progresses
- [ ] Progress bar reflects actual progress percentage
- [ ] Dashboard shows "Complete" state when done
- [ ] Console logs confirm events are being received and processed

## Testing
1. Open browser dev tools → Console
2. Run Light Research query
3. Watch for `[LIGHT_RESEARCH] Event received:` logs
4. Verify event data contains expected fields
5. Verify dashboard updates match event data
