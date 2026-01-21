# LR-008: Move V2 into Backend and Replace Old Implementation

## Overview
Move Light Research V2 from `/margot/light-research/` into `/margot-backend/app/services/light_research/`, replacing the old 4-agent implementation.

## Steps

### 1. Backup old implementation
```bash
cd /Users/user/Projects/Margot/margot/margot-backend/app/services
mv light_research light_research_old
```

### 2. Create new directory and copy V2 files
```bash
mkdir light_research
cp /Users/user/Projects/Margot/margot/light-research/models.py light_research/
cp /Users/user/Projects/Margot/margot/light-research/research_agents.py light_research/
cp /Users/user/Projects/Margot/margot/light-research/synthesis.py light_research/
cp /Users/user/Projects/Margot/margot/light-research/orchestrator.py light_research/
cp /Users/user/Projects/Margot/margot/light-research/__init__.py light_research/
cp /Users/user/Projects/Margot/margot/light-research/test_integration.py light_research/
```

### 3. Update service imports in orchestrator.py
Change:
```python
from app.services.llm_service import LLMService
from app.services.firecrawl_service import FirecrawlService
```
These paths are already correct for the backend location. Verify they work.

### 4. Update router imports
In `margot-backend/app/routers/light_research.py`, update imports to use V2 classes:

```python
# Old imports (remove)
from app.services.light_research.specialized_orchestrator import (
    SpecializedResearchOrchestrator,
    OrchestrationResult,
)
from app.services.light_research.specialized_synthesis import (
    ResearchSynthesizer,
    SynthesisResult,
)

# New imports (add)
from app.services.light_research.orchestrator import LightResearchOrchestrator
from app.services.light_research.models import OrchestrationResult, FinalReport
```

### 5. Update router to use V2 orchestrator
In `run_research_background()` function:

```python
# Old
orchestrator = SpecializedResearchOrchestrator(
    user_id=user_id,
    connection_id=connection_id,
    emit_event=emit_event,
)
orchestration_result = await orchestrator.run_parallel(query)

# New (same signature - should just work)
orchestrator = LightResearchOrchestrator(
    user_id=user_id,
    connection_id=connection_id,
    emit_event=emit_event,
)
orchestration_result = await orchestrator.run_parallel(query)
```

### 6. Update synthesis call
V2 handles synthesis internally in `run_parallel()`. Remove the separate synthesis step:

```python
# Old - remove this block
synthesizer = ResearchSynthesizer()
synthesis_result = await synthesizer.synthesize(orchestration_result)

# New - synthesis is included in orchestration_result
# orchestration_result.report already contains the final report
```

### 7. Update result handling
Map V2 result fields to what the router expects:

```python
# Old
research["report"] = synthesis_result.report
research["knowledge_graph"] = synthesis_result.knowledge_graph

# New
research["report"] = orchestration_result.report
research["knowledge_graph"] = None  # V2 doesn't generate knowledge graph
```

### 8. Run tests
```bash
cd /Users/user/Projects/Margot/margot/margot-backend
python -m pytest app/services/light_research/test_integration.py -v
```

### 9. Manual verification
```bash
# Start backend
cd /Users/user/Projects/Margot/margot/margot-backend
uvicorn app.main:app --reload

# Test endpoint
curl -X POST http://localhost:8000/api/light-research/start \
  -H "Content-Type: application/json" \
  -d '{"query": "AI coding agents 2025", "user_id": "test"}'
```

## Rollback
If anything breaks:
```bash
cd /Users/user/Projects/Margot/margot/margot-backend/app/services
rm -rf light_research
mv light_research_old light_research
```

## Files Changed
- `margot-backend/app/services/light_research/` - replaced entirely
- `margot-backend/app/routers/light_research.py` - updated imports and orchestrator usage

## Notes
- V2 doesn't generate knowledge graphs. If the UI relies on `/knowledge-graph` endpoint, it will return null.
- V2 uses task-based architecture (subtopic researchers) instead of perspective-based (Explorer/Analyst/etc.)
- Event format is compatible (`research_progress` with `state`, `sources_found`, `facts_extracted`)
