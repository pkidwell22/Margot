# LR-009: Update Frontend for V2 Task-Based Architecture

## Problem
`margot-ui/src/components/LightResearchProgress.tsx` is hardcoded for the old 4-agent system (Explorer, Analyst, Synthesizer, Specialist). V2 uses dynamic subtopic researchers.

## File to Update
`/Users/user/Projects/Margot/margot/margot-ui/src/components/LightResearchProgress.tsx`

## Current (Wrong)
```tsx
const AGENT_INFO: Record<AgentType, { label: string; role: string }> = {
  explorer: { label: 'Explorer', role: 'Broad Discovery' },
  analyst: { label: 'Analyst', role: 'Fact Verification' },
  synthesizer: { label: 'Synthesizer', role: 'Pattern Recognition' },
  specialist: { label: 'Specialist', role: 'Domain Expertise' },
};
const AGENT_ORDER: AgentType[] = ['explorer', 'analyst', 'synthesizer', 'specialist'];
```

## V2 Architecture
V2 sends these event states:
- `planning` - Planner decomposing query into subtopics
- `researching` - N subtopic researchers working in parallel
- `synthesizing` - Merging findings into final report
- `complete` / `failed`

V2 event schema:
```json
{
  "type": "research_progress",
  "data": {
    "state": "researching",
    "progress_percent": 45,
    "sources_found": 12,
    "facts_extracted": 34,
    "current_subtopic": "Market trends",
    "subtopics_completed": 1,
    "subtopics_total": 3
  }
}
```

## New UI Design
Replace 4 fixed agent columns with:

### Phase-Based Progress
```
┌──────────────────────────────────────────────────────────────┐
│  Light Research in Progress                                   │
│  Researching 3 subtopics in parallel                         │
├──────────────────────────────────────────────────────────────┤
│  ○ Planning          ● Researching           ○ Synthesizing  │
│    Complete            In Progress              Waiting       │
├──────────────────────────────────────────────────────────────┤
│  Subtopics:                                                   │
│  ✓ Market trends (5 sources, 12 facts)                       │
│  ● Technical implementation (3 sources, 8 facts)             │
│  ○ Competitive landscape (pending)                           │
├──────────────────────────────────────────────────────────────┤
│  Total: 8 sources, 20 facts extracted                        │
│  Progress: 45%                                                │
└──────────────────────────────────────────────────────────────┘
```

## Implementation

### 1. Update TypeScript types in useChat.ts
```tsx
// Old
export type AgentType = 'explorer' | 'analyst' | 'synthesizer' | 'specialist';

// New
export type ResearchPhase = 'planning' | 'researching' | 'synthesizing' | 'complete' | 'failed';

export interface SubtopicProgress {
  name: string;
  status: 'pending' | 'running' | 'complete' | 'error';
  sources: number;
  facts: number;
}

export interface LightResearchProgress {
  isActive: boolean;
  phase: ResearchPhase;
  progressPercent: number;
  sourcesFound: number;
  factsExtracted: number;
  subtopics: SubtopicProgress[];
  currentSubtopic?: string;
  error?: string;
}
```

### 2. Update event handler in useChat.ts
```tsx
// Handle V2 research_progress events
if (event.type === 'research_progress') {
  const data = event.data;
  setLightResearchProgress({
    isActive: true,
    phase: data.state as ResearchPhase,
    progressPercent: data.progress_percent || 0,
    sourcesFound: data.sources_found || 0,
    factsExtracted: data.facts_extracted || 0,
    subtopics: data.subtopics || [],
    currentSubtopic: data.current_subtopic,
  });
}
```

### 3. Rewrite LightResearchProgress.tsx
Replace the entire component with phase-based UI showing:
- Three-phase progress indicator (Planning → Researching → Synthesizing)
- Dynamic subtopic list with individual progress
- Cumulative totals (sources, facts)
- Overall progress percentage

### 4. Update CSS
Update `LightResearchProgress.css` to style:
- Phase indicator row
- Subtopic list (variable length)
- Progress bar

## Acceptance Criteria
- [ ] No hardcoded Explorer/Analyst/Synthesizer/Specialist references
- [ ] Shows dynamic subtopic list from backend
- [ ] Progress bar reflects `progress_percent`
- [ ] Phase indicator shows current phase
- [ ] Subtopics show individual source/fact counts
- [ ] Works with 2-5 subtopics (variable)

## Rollback
```bash
git checkout HEAD -- margot-ui/src/components/LightResearchProgress.tsx
git checkout HEAD -- margot-ui/src/components/LightResearchProgress.css
git checkout HEAD -- margot-ui/src/hooks/useChat.ts
```
