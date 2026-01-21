# LR-015: Fix Remaining Progress and Status Issues

## Problems Identified (from Codex analysis)

### 1. Progress still jumps forward erratically
- Monotonic guard prevents backwards jumps ✅
- But progress is still **index-based** in event factories
- Higher-index subtopic finishing early causes large forward jumps
- Example: subtopic 3 finishes first → jumps to 70%, then subtopic 1 finishes → stays at 70%

### 2. Phase indicators don't update until completion
- Planning/Researching/Synthesizing all light up at the end
- Frontend receives `data.state` but phase transitions aren't being sent correctly during research

### 3. Subtopic statuses stay "pending"
- Initial planning event sends subtopics with status ✅
- But subsequent events don't include updated subtopics array
- Frontend keeps initial list, statuses never change to "running" → "complete"

---

## Fix 1: Cumulative-Based Progress

### File: `models_v2.py`

Remove index-based calculation. Use cumulative completion instead.

**Current (jumps forward):**
```python
def create_subtopic_search_complete_event(...):
    subtopic_allocation = 70 / total
    subtopic_base = 10 + (index * subtopic_allocation)  # INDEX-BASED
    progress = int(subtopic_base + (subtopic_allocation * 0.30))
```

**Fixed (cumulative):**
```python
def create_subtopic_search_complete_event(
    subtopic: Subtopic,
    index: int,
    total: int,
    urls_found: int,
    cumulative_sources: int = 0,
    cumulative_facts: int = 0,
    subtopics_completed: int = 0,  # How many subtopics fully done
) -> ResearchEvent:
    """
    Progress based on COMPLETED work, not position.
    
    Range: 10% (planning done) to 80% (all subtopics done)
    Formula: 10 + (subtopics_completed / total) * 70
    
    For in-progress work, add small increment but don't jump ahead.
    """
    # Base: completed subtopics
    base_progress = 10 + int((subtopics_completed / total) * 70)
    
    # Add small increment for "in progress" indication (max 5%)
    in_progress_bonus = min(5, int((cumulative_sources / max(total * 3, 1)) * 5))
    
    progress = base_progress + in_progress_bonus
    
    return ResearchEvent(
        event_type="subtopic_search_complete",
        phase=ResearchPhase.RESEARCHING,
        progress_percent=progress,
        data={...},
    )
```

Apply same fix to:
- `create_subtopic_search_complete_event`
- `create_subtopic_scrape_complete_event`
- `create_subtopic_compress_complete_event`
- `create_subtopic_started_event`
- `create_subtopic_complete_event`

### File: `research_agents_v2.py`

Pass `subtopics_completed` count to all event factories:

```python
class ResearchCoordinator:
    async def plan_and_research(...):
        subtopics_completed = 0  # Track completions
        
        async def do_research(st: Subtopic, idx: int) -> SubtopicFindings:
            nonlocal subtopics_completed, cumulative_sources, cumulative_facts
            
            # Pass completion count to events
            await emit(create_subtopic_started_event(
                st, idx, len(plan.subtopics),
                cumulative_sources, cumulative_facts,
                subtopics_completed=subtopics_completed,  # ADD
            ))
            
            finding = await SubtopicResearcher(...).research_subtopic(
                subtopic=st,
                index=idx,
                total=len(plan.subtopics),
                emit_event=emit,
                cumulative_sources=cumulative_sources,
                cumulative_facts=cumulative_facts,
                subtopics_completed=subtopics_completed,  # ADD
            )
            
            # Update counts AFTER completion
            subtopics_completed += 1
            cumulative_sources += finding.source_count
            cumulative_facts += finding.fact_count
            
            await emit(create_subtopic_complete_event(
                finding, idx, len(plan.subtopics),
                cumulative_sources, cumulative_facts,
                subtopics_completed=subtopics_completed,  # ADD
            ))
            
            return finding
```

---

## Fix 2: Phase Indicators Update Correctly

### File: `models_v2.py`

Ensure `data.state` maps correctly to frontend phases:

```python
def _map_phase_to_state(self) -> str:
    """Map internal phase to frontend state string"""
    mapping = {
        ResearchPhase.PLANNING: "planning",      # Was "exploring"
        ResearchPhase.RESEARCHING: "researching", # Was "exploring"  
        ResearchPhase.SYNTHESIZING: "synthesizing", # Was "generating_report"
        ResearchPhase.COMPLETE: "complete",
        ResearchPhase.FAILED: "failed",
    }
    return mapping.get(self.phase, "researching")
```

**Note:** Check if frontend expects `"planning"` or `"exploring"`. If frontend uses different strings, update the mapping OR update frontend.

### File: `useChat.ts` (frontend)

Verify phase mapping:
```typescript
// Current
phase: (data.state || prev.phase) as ResearchPhase,

// data.state values from backend: "planning", "researching", "synthesizing", "complete"
// ResearchPhase type: 'planning' | 'researching' | 'synthesizing' | 'complete' | 'failed'
```

If backend sends `"exploring"` but frontend expects `"planning"`, add mapping:
```typescript
const mapState = (state: string): ResearchPhase => {
  if (state === 'exploring') return 'researching';
  if (state === 'generating_report') return 'synthesizing';
  return state as ResearchPhase;
};

phase: mapState(data.state) || prev.phase,
```

---

## Fix 3: Subtopic Statuses Update

### File: `research_agents_v2.py`

Track subtopic statuses and include full array in EVERY event:

```python
class ResearchCoordinator:
    async def plan_and_research(...):
        # Track status of each subtopic
        subtopic_statuses: Dict[str, str] = {}  # {"subtopic_1": "pending", ...}
        subtopic_stats: Dict[str, Dict] = {}    # {"subtopic_1": {"sources": 0, "facts": 0}, ...}
        
        # Initialize all as pending
        for st in plan.subtopics:
            subtopic_statuses[st.id] = "pending"
            subtopic_stats[st.id] = {"sources": 0, "facts": 0}
        
        def build_subtopics_array() -> List[Dict]:
            """Build full subtopics array with current statuses"""
            return [
                {
                    "id": st.id,
                    "title": st.title,
                    "status": subtopic_statuses[st.id],
                    "sources": subtopic_stats[st.id]["sources"],
                    "facts": subtopic_stats[st.id]["facts"],
                }
                for st in plan.subtopics
            ]
        
        async def do_research(st: Subtopic, idx: int) -> SubtopicFindings:
            # Mark as running
            subtopic_statuses[st.id] = "running"
            
            await emit(ResearchEvent(
                event_type="subtopic_started",
                phase=ResearchPhase.RESEARCHING,
                progress_percent=...,
                data={
                    "message": f"Researching: {st.title}",
                    "subtopics": build_subtopics_array(),  # FULL ARRAY
                    "sources_found": cumulative_sources,
                    "facts_extracted": cumulative_facts,
                },
            ))
            
            finding = await SubtopicResearcher(...).research_subtopic(...)
            
            # Mark as complete, update stats
            subtopic_statuses[st.id] = "complete"
            subtopic_stats[st.id] = {
                "sources": finding.source_count,
                "facts": finding.fact_count,
            }
            
            await emit(ResearchEvent(
                event_type="subtopic_complete",
                phase=ResearchPhase.RESEARCHING,
                progress_percent=...,
                data={
                    "message": f"Completed: {st.title}",
                    "subtopics": build_subtopics_array(),  # FULL ARRAY
                    "sources_found": cumulative_sources,
                    "facts_extracted": cumulative_facts,
                },
            ))
            
            return finding
```

### File: `SubtopicResearcher.research_subtopic()` in `research_agents_v2.py`

Also pass subtopics array to intermediate events (search_complete, scrape_complete, compress_complete):

```python
async def research_subtopic(
    self,
    subtopic: Subtopic,
    ...,
    all_subtopics: List[Dict] = None,  # ADD: Full array for events
) -> SubtopicFindings:
    # ... search ...
    
    if emit_event:
        await emit_event(ResearchEvent(
            ...,
            data={
                "subtopics": all_subtopics,  # Include full array
                ...
            },
        ))
```

---

## Summary of Changes

| File | Change |
|------|--------|
| `models_v2.py` | Use cumulative progress, fix state mapping |
| `research_agents_v2.py` | Track subtopic statuses, pass full array in events |
| `useChat.ts` | Map state strings if needed |

---

## Acceptance Criteria

- [ ] Progress bar increments smoothly (no large forward jumps)
- [ ] Planning indicator lights up during planning phase
- [ ] Researching indicator lights up during research phase
- [ ] Synthesizing indicator lights up during synthesis phase
- [ ] Subtopic statuses change: pending → running → complete
- [ ] Per-subtopic source/fact counts display correctly

---

## Testing

1. Start research with 4 subtopics
2. Watch Planning indicator - should light up first
3. Watch Researching indicator - should light up when subtopics start
4. Watch subtopics list - statuses should change from ○ to ● to ✓
5. Watch progress bar - should increment steadily, never jump >15% at once
6. Watch Synthesizing indicator - should light up near the end
7. All indicators show ✓ when complete
