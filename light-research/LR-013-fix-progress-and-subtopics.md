# LR-013: Fix Progress Bar and Subtopic Display

## Problem 1: Progress bar jumps around
Subtopics run in **parallel** with `asyncio.gather()`, but progress is calculated based on subtopic **index**:
```python
subtopic_base = 10 + (index * subtopic_allocation)
```

Events arrive out of order, so progress goes: 20 → 65 → 40 → 75 → 50 (jumps backwards)

## Problem 2: Subtopics display as "Subtopic" instead of names
Backend sends array of **strings**:
```python
"subtopics": [s.title for s in plan.subtopics]  # ["Trump tensions", "NATO response", ...]
```

Frontend expects array of **objects**:
```typescript
st.id     // undefined (st is a string)
st.title  // undefined → falls back to "Subtopic"
```

---

## Fix 1: Progress Calculation (Backend)

### File: `models_v2.py`

Change progress to be based on **completed work**, not index position.

**Current (broken):**
```python
def create_subtopic_search_complete_event(...):
    subtopic_allocation = 70 / total
    subtopic_base = 10 + (index * subtopic_allocation)  # Based on INDEX
    progress = int(subtopic_base + (subtopic_allocation * 0.30))
```

**Fixed:**
Track cumulative completion instead of per-subtopic progress. Progress should only ever go UP.

```python
def create_subtopic_search_complete_event(
    subtopic: Subtopic,
    index: int,
    total: int,
    urls_found: int,
    cumulative_sources: int = 0,
    cumulative_facts: int = 0,
    subtopics_completed: int = 0,  # ADD THIS
) -> ResearchEvent:
    """
    Progress = 10 (planning done) + (subtopics_completed / total) * 70 + partial_progress
    
    For parallel execution, use cumulative completion, not index position.
    """
    # Base progress from completed subtopics
    completed_progress = (subtopics_completed / total) * 70
    
    # Partial progress for in-flight subtopics (estimate ~10% for search step)
    # Don't add per-subtopic partial progress - it causes jumping
    
    progress = int(10 + completed_progress + 5)  # +5 for "in progress" indication
    
    return ResearchEvent(...)
```

**Alternative simpler fix:**
Just use cumulative sources/facts to estimate progress:
```python
def calculate_progress_from_cumulative(phase, sources, facts, expected_sources=20, expected_facts=15):
    if phase == "planning": return 5
    if phase == "synthesizing": return 90
    if phase == "complete": return 100
    
    # Researching: estimate from cumulative work
    source_progress = min(sources / expected_sources, 1.0) * 40
    fact_progress = min(facts / expected_facts, 1.0) * 40
    return int(10 + source_progress + fact_progress)  # 10-90 range
```

### File: `research_agents_v2.py`

Update event emissions to track monotonically increasing progress:

```python
class ResearchCoordinator:
    async def plan_and_research(...):
        # Track maximum progress seen (never go backwards)
        max_progress = 10
        
        async def emit_with_monotonic_progress(event):
            nonlocal max_progress
            # Ensure progress only increases
            if event.progress_percent > max_progress:
                max_progress = event.progress_percent
            else:
                event.progress_percent = max_progress
            await emit(event)
```

---

## Fix 2: Subtopic Format (Backend + Frontend)

### Backend: `models_v2.py`

Change `create_planning_complete_event` to send objects, not strings:

**Current (broken):**
```python
def create_planning_complete_event(plan: ResearchPlan) -> ResearchEvent:
    return ResearchEvent(
        ...
        data={
            "subtopics": [s.title for s in plan.subtopics],  # STRINGS
        },
    )
```

**Fixed:**
```python
def create_planning_complete_event(plan: ResearchPlan) -> ResearchEvent:
    return ResearchEvent(
        ...
        data={
            "subtopics": [
                {
                    "id": s.id,
                    "title": s.title,
                    "status": "pending",
                    "sources": 0,
                    "facts": 0,
                }
                for s in plan.subtopics
            ],
        },
    )
```

### Backend: All subtopic events

Each event should include the FULL subtopics array with updated statuses:

```python
def create_subtopic_complete_event(
    finding: SubtopicFindings,
    index: int,
    total: int,
    cumulative_sources: int,
    cumulative_facts: int,
    all_subtopics: List[Subtopic],  # ADD: full list
    subtopic_statuses: Dict[str, str],  # ADD: {"subtopic_1": "complete", "subtopic_2": "running", ...}
) -> ResearchEvent:
    return ResearchEvent(
        ...
        data={
            "subtopics": [
                {
                    "id": s.id,
                    "title": s.title,
                    "status": subtopic_statuses.get(s.id, "pending"),
                    "sources": ...,  # From findings if available
                    "facts": ...,
                }
                for s in all_subtopics
            ],
        },
    )
```

### Frontend: `useChat.ts` (defensive fix)

Handle both string and object formats:

```typescript
const subtopics: SubtopicProgress[] = (data.subtopics || []).map((st: any, idx: number) => {
  // Handle both string and object formats
  if (typeof st === 'string') {
    return {
      id: `subtopic_${idx}`,
      title: st,
      status: 'pending' as const,
      sources: 0,
      facts: 0,
    };
  }
  return {
    id: st.id || `subtopic_${idx}`,
    title: st.title || st.name || 'Subtopic',
    status: st.status || 'pending',
    sources: st.sources || 0,
    facts: st.facts || 0,
  };
});
```

---

## Implementation Order

1. **Frontend defensive fix** (useChat.ts) - handle string format immediately
2. **Backend event format** (models_v2.py) - send proper objects
3. **Backend progress** (models_v2.py + research_agents_v2.py) - monotonic progress

---

## Acceptance Criteria

- [ ] Progress bar only goes UP, never backwards
- [ ] Subtopics show actual names ("Trump Greenland tensions") not "Subtopic"
- [ ] Subtopic statuses update (pending → running → complete)
- [ ] Sources/facts increment correctly per subtopic

---

## Testing

1. Run Light Research query with 3+ subtopics
2. Watch progress bar - should increment smoothly 10% → 20% → 30% → ... → 100%
3. Watch subtopics list - names should appear, statuses should change
4. Verify console shows `[LIGHT_RESEARCH_V2]` events with proper subtopic data
