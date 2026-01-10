# Deep Research Implementation Guide

## Quick Start

This guide provides the implementation order and key integration points for building Margot's deep research feature in a single focused day.

## Implementation Order

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  MORNING (4-5 hours)                                                        │
│                                                                              │
│  DR-001: Models & State (1.5h)                                              │
│     └─► Creates foundation all other components use                         │
│                                                                              │
│  DR-002: Perspective Discovery (1h)                                         │
│     └─► STORM-inspired multi-angle research planning                        │
│                                                                              │
│  DR-003: Research Subagent (2h)                                             │
│     └─► Core research loop: search → extract → evaluate → iterate           │
├─────────────────────────────────────────────────────────────────────────────┤
│  AFTERNOON (4-5 hours)                                                       │
│                                                                              │
│  DR-004: Orchestrator & SSE (1.5h)                                          │
│     └─► Coordinates everything, streams real-time updates                   │
│                                                                              │
│  DR-005: Synthesis & Citations (1.5h)                                       │
│     └─► Combines findings into professional report                          │
│                                                                              │
│  DR-006: React Dashboard (2h)                                               │
│     └─► Visual progress, the "wow factor"                                   │
├─────────────────────────────────────────────────────────────────────────────┤
│  EVENING (optional, 1h)                                                      │
│                                                                              │
│  DR-007: Memory & Hybrid Sources                                            │
│     └─► Margot's unique differentiators                                     │
└─────────────────────────────────────────────────────────────────────────────┘
```

## File Creation Checklist

### Backend Files

```bash
# Create directory structure
mkdir -p margot-backend/app/services/deep_research
mkdir -p margot-backend/app/models

# Core files to create
touch margot-backend/app/models/research.py              # DR-001
touch margot-backend/app/services/deep_research/__init__.py
touch margot-backend/app/services/deep_research/perspective.py    # DR-002
touch margot-backend/app/services/deep_research/subagent.py       # DR-003
touch margot-backend/app/services/deep_research/orchestrator.py   # DR-004
touch margot-backend/app/services/deep_research/synthesis.py      # DR-005
touch margot-backend/app/services/deep_research/citation.py       # DR-005
touch margot-backend/app/routers/research.py                      # DR-004

# Optional (DR-007)
touch margot-backend/app/services/deep_research/memory_integration.py
touch margot-backend/app/services/deep_research/hybrid_sources.py
```

### Frontend Files

```bash
# Create directory structure
mkdir -p margot-ui/src/components/research
mkdir -p margot-ui/src/hooks

# Core files to create
touch margot-ui/src/hooks/useDeepResearch.ts                       # DR-006
touch margot-ui/src/components/research/DeepResearchDashboard.tsx  # DR-006
touch margot-ui/src/components/research/PhaseProgress.tsx          # DR-006
touch margot-ui/src/components/research/PerspectiveCard.tsx        # DR-006
touch margot-ui/src/components/research/SourcesFeed.tsx            # DR-006
touch margot-ui/src/components/research/FactsList.tsx              # DR-006
touch margot-ui/src/components/research/ResearchReport.tsx         # DR-006
touch margot-ui/src/components/research/DeepResearch.css           # DR-006
```

## Key Integration Points

### 1. Register Router (main.py)

```python
from app.routers import research

app.include_router(research.router)
```

### 2. Add Dependencies (dependencies.py)

```python
from app.services.search_service import SearchService

def get_search_service() -> SearchService:
    return SearchService()
```

### 3. Environment Variables (.env)

```bash
# Deep Research Settings
DEEP_RESEARCH_MAX_PERSPECTIVES=5
DEEP_RESEARCH_MAX_ITERATIONS=5
DEEP_RESEARCH_SUBAGENT_TIMEOUT=60
```

### 4. Frontend Integration (App.tsx)

```tsx
import { DeepResearchDashboard } from './components/research/DeepResearchDashboard';

// Add toggle or menu item to open research dashboard
const [showResearch, setShowResearch] = useState(false);

{showResearch && (
  <DeepResearchDashboard
    userId={userId}
    onClose={() => setShowResearch(false)}
  />
)}
```

## Testing Checkpoints

### After DR-001 (Models)
```bash
pytest tests/test_research_models.py -v
```

### After DR-003 (Subagent)
```bash
# Test single subagent execution
python -c "
import asyncio
from app.services.deep_research.subagent import ResearchSubagent
# Quick smoke test
"
```

### After DR-004 (Orchestrator)
```bash
# Test SSE streaming
curl -X POST http://localhost:8000/api/research/start \
  -H "Content-Type: application/json" \
  -d '{"query": "What are AI agents?", "user_id": "test"}' \
  --no-buffer
```

### After DR-006 (Frontend)
- Open browser to `http://localhost:1420`
- Click research toggle
- Enter query and watch progress
- Verify all phase transitions visible
- Check final report renders properly

## Performance Targets

| Metric | Target | Measurement |
|--------|--------|-------------|
| Simple query (2 perspectives) | < 30s | Time to complete |
| Standard query (4 perspectives) | < 90s | Time to complete |
| First event latency | < 2s | Time to first SSE event |
| Perspective discovery | < 10s | Phase 2 duration |
| Parallel speedup | 50-70% | vs sequential baseline |

## Common Issues & Solutions

### Issue: SSE events not streaming
**Solution**: Check CORS headers, ensure `X-Accel-Buffering: no`

### Issue: Subagents timing out
**Solution**: Increase `DEEP_RESEARCH_SUBAGENT_TIMEOUT` to 90s

### Issue: Too few findings extracted
**Solution**: Lower coverage threshold from 0.8 to 0.6, increase max iterations

### Issue: Report citations failing
**Solution**: Lower similarity threshold from 0.7 to 0.5

### Issue: Memory integration errors
**Solution**: Ensure DB connection passed correctly, check user_id

## Demo Script

When showing the feature:

1. **Start with a compelling query**
   - "What are the latest developments in AI agents for enterprise software?"
   - Not too simple, not too complex

2. **Point out key features as they happen**
   - "Notice how we're exploring this from 4 different perspectives..."
   - "See the sources coming in from different domains..."
   - "Watch the coverage score increase as we fill gaps..."

3. **Highlight the final output**
   - Table of contents
   - Proper citations
   - Export capability

4. **Mention differentiators**
   - "Unlike ChatGPT, we can also search your Google Drive..."
   - "The memory system remembers your research preferences..."

## Success Criteria

✅ **Visual Impact**: Research progress visible in real-time
✅ **Quality Output**: Reports with proper citations and structure
✅ **Speed**: 90% of research complete in under 2 minutes
✅ **Reliability**: Graceful handling of failed searches/subagents
✅ **Uniqueness**: Memory integration + hybrid sources differentiates from competitors

## After Implementation

1. **Document the feature** in agents.md
2. **Add to changelog** with screenshots
3. **Create demo video** showing the feature in action
4. **Write blog post** explaining the architecture
5. **Gather feedback** and iterate

---

Good luck! This feature will be impressive when complete. The real-time visual progress combined with the professional report output is what makes it stand out.
