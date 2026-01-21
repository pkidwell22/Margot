# LR-005: Update Exports in __init__.py

## Problem
After LR-001 adds OrchestrationResult, it must be exported for router compatibility.

## Changes

### Add OrchestrationResult to imports

```python
from .models import (
    # Core types
    ResearchPhase,
    ResearchState,
    ResearchEvent,
    FinalReport,
    Citation,
    OrchestrationResult,  # ADD THIS - required for router
    
    # Planning
    ResearchPlan,
    Subtopic,
    
    # Research
    SubtopicFindings,
    Source,
)
```

### Add to __all__

```python
__all__ = [
    # Main entry point
    "LightResearchOrchestrator",
    "LightResearchConfig",
    "create_light_research",
    
    # Core models
    "ResearchPhase",
    "ResearchState",
    "ResearchEvent",
    "FinalReport",
    "Citation",
    "OrchestrationResult",  # ADD THIS
    
    # Planning
    "ResearchPlan",
    "Subtopic",
    
    # Research
    "SubtopicFindings",
    "Source",
    "ResearchConfig",
    "ResearchPlanner",
    "SubtopicResearcher",
    "ResearchCoordinator",
    
    # Synthesis
    "SynthesisConfig",
    "ReportSynthesizer",
]
```

## Verify imports work

```python
from light_research import (
    LightResearchOrchestrator,
    OrchestrationResult,
    ResearchEvent,
    FinalReport,
)

# Should not raise ImportError
```

## Dependencies
- Implement after LR-001 (which adds OrchestrationResult to models.py)
