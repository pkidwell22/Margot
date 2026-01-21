# LR-012: Update Chat Router to Use V2 Orchestrator

## Problem
The chat router (`chat.py`) is the actual entry point when users ask Margot questions. It still imports and uses the OLD 4-agent `SpecializedResearchOrchestrator` instead of V2.

The `light_research.py` router was updated to V2, but that's not what Margot uses.

## File to Fix
`/Users/user/Projects/Margot/margot/margot-backend/app/routers/chat.py`

## Current Code (Lines ~2858-2924)

```python
# OLD - Line 2858
from app.services.light_research.specialized_orchestrator import (
    SpecializedResearchOrchestrator,
    OrchestrationResult,
)

# OLD - Line 2924
orchestrator = SpecializedResearchOrchestrator(
    user_id=user_id,
    connection_id=connection_id,
    emit_event=emit_event,
)
orchestration_result = await orchestrator.run_parallel(query)
```

## Fix

### 1. Update imports (around line 2858)
```python
# NEW
from app.services.light_research.orchestrator_v2 import (
    LightResearchOrchestrator,
    LightResearchConfig,
)
from app.services.light_research.models_v2 import (
    OrchestrationResult,
)
```

### 2. Update orchestrator instantiation (around line 2924)
```python
# NEW
orchestrator = LightResearchOrchestrator(
    user_id=user_id,
    connection_id=connection_id,
    emit_event=emit_event,
)
orchestration_result = await orchestrator.run_parallel(query)
```

### 3. Update report formatting (around line 3068)
```python
# OLD
report_content += f"\n---\n*Research completed in {report.execution_time_seconds:.1f} seconds using 4 specialized agents*"

# NEW
report_content += f"\n---\n*Research completed in {report.execution_time_seconds:.1f} seconds using task-based research*"
```

### 4. Update any synthesis calls
V2 handles synthesis internally. Remove separate synthesis step if present:
```python
# OLD - remove if present
from app.services.light_research.specialized_synthesis import ResearchSynthesizer
synthesizer = ResearchSynthesizer()
synthesis_result = await synthesizer.synthesize(orchestration_result)

# NEW - synthesis is included in orchestration_result
# orchestration_result.report already contains the final report
```

## Search for all OLD references
```bash
grep -n "SpecializedResearchOrchestrator\|specialized_orchestrator" /Users/user/Projects/Margot/margot/margot-backend/app/routers/chat.py
```

Replace ALL instances.

## Acceptance Criteria
- [ ] No imports from `specialized_orchestrator` in chat.py
- [ ] Uses `LightResearchOrchestrator` from `orchestrator_v2`
- [ ] Uses `OrchestrationResult` from `models_v2`
- [ ] Report doesn't mention "4 specialized agents"
- [ ] OpenRouter logs show `grok-4.1-fast` (not DeepSeek/Gemini)

## Verification
1. Restart backend after changes
2. Ask Margot a research question
3. Check OpenRouter logs for model usage
4. Verify report doesn't show Explorer/Analyst/Synthesizer/Specialist sections

## Rollback
```bash
git checkout HEAD -- margot-backend/app/routers/chat.py
```
