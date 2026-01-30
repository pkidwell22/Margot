# Ticket 05: Threshold Configuration & Debug Endpoint (REVISED v3)

**Status**: 🟡 Not Started  
**Priority**: P1 - Important  
**Effort**: 1-2 hours  
**Dependencies**: Ticket 04  
**Updated**: 2025-01-30 (v3 - line anchors)

---

## Objective

Enhance the existing debug endpoint to show partition results. Add runtime config endpoint for threshold tuning.

**Key requirement**: Maintain backward compatibility with existing debug endpoint format.

---

## Code Anchors

| What | File | Lines |
|------|------|-------|
| **Debug endpoint** | `app/routers/skills.py` | 518-632 |
| Config settings | `app/config.py` | 120-123 |
| SkillMetadata | `app/services/skills/types.py` | find class |

---

## Implementation

### Step 1: Enhance Debug Endpoint

**File**: `margot-backend/app/routers/skills.py`  
**Location**: Lines 518-632 (existing debug endpoint)

Add partition information to the response:

```python
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from app.config import settings
from app.services.skills_selector import score_all_candidates, partition_skills
from app.services.skills.prompt_builder import build_skill_context
from app.services.skills.types import AgentType, SkillMatchReason


class DebugSelectRequest(BaseModel):
    task: str = Field(..., description="User message/task to test")
    agent_type: str = Field("coordinator", description="Agent type")
    url: Optional[str] = Field(None, description="Optional URL context")
    # Threshold overrides for testing
    high_threshold: Optional[int] = Field(None, description="Override high threshold")
    low_threshold: Optional[int] = Field(None, description="Override low threshold")
    inject_budget_tokens: Optional[int] = Field(None, description="Override inject budget")
    # Debug options
    include_zero_scores: bool = Field(False, description="Include non-matching skills")


class SkillReasonDebug(BaseModel):
    type: str
    detail: str
    score: int


class SkillDebugInfo(BaseModel):
    name: str
    score: int
    reasons: List[SkillReasonDebug]
    token_estimate: Optional[int] = None


class PartitionDebugInfo(BaseModel):
    inject: List[SkillDebugInfo]
    available: List[SkillDebugInfo]
    ignored: List[SkillDebugInfo]
    inject_token_total: int
    thresholds: Dict[str, int]


class DebugSelectResponse(BaseModel):
    # Keep existing fields for backward compatibility
    # ... check current response format and include those ...
    
    # NEW: Partition info
    all_candidates: List[SkillDebugInfo]
    total_candidates: int
    partition: PartitionDebugInfo
    context_preview: str
    context_length: int
    config: Dict[str, Any]


def _match_to_debug(match) -> SkillDebugInfo:
    """Convert SkillMatch to debug format"""
    return SkillDebugInfo(
        name=match.name,
        score=match.score,
        reasons=[
            SkillReasonDebug(type=r.type, detail=r.detail, score=r.score)
            for r in match.reasons
        ],
        token_estimate=match.token_estimate
    )


@router.post("/debug-select", response_model=DebugSelectResponse)
async def debug_select_skills(
    request: DebugSelectRequest,
    skills_manager: SkillsManager = Depends(get_skills_manager)
):
    """
    Debug skill selection and partitioning.
    
    Shows all scored candidates, how they partition, and generated context.
    """
    # Resolve agent type
    try:
        agent_type = AgentType(request.agent_type)
    except ValueError:
        agent_type = AgentType.COORDINATOR
    
    # Resolve thresholds
    high = request.high_threshold
    if high is None:
        high = (settings.skill_coordinator_high_threshold 
                if agent_type == AgentType.COORDINATOR 
                else 150)
    
    low = request.low_threshold
    if low is None:
        low = (settings.skill_coordinator_low_threshold 
               if agent_type == AgentType.COORDINATOR 
               else 80)
    
    inject_budget = request.inject_budget_tokens or settings.skill_inject_budget_tokens
    
    # Score ALL candidates
    candidates = score_all_candidates(
        task=request.task,
        agent_type=agent_type,
        skills_manager=skills_manager,
        url=request.url,
        include_zero_scores=request.include_zero_scores
    )
    
    # Partition (only if we have matching candidates)
    matching_candidates = [c for c in candidates if c.score > 0]
    
    if matching_candidates:
        partitioned = partition_skills(
            candidates=matching_candidates,
            agent_type=agent_type,
            skills_manager=skills_manager,
            high_threshold=high,
            low_threshold=low,
            inject_budget_tokens=inject_budget
        )
        context = build_skill_context(partitioned)
        
        partition_info = PartitionDebugInfo(
            inject=[_match_to_debug(s) for s in partitioned.inject],
            available=[_match_to_debug(s) for s in partitioned.available],
            ignored=[_match_to_debug(s) for s in partitioned.ignored],
            inject_token_total=partitioned.inject_token_total,
            thresholds={"high": high, "low": low}
        )
    else:
        context = ""
        partition_info = PartitionDebugInfo(
            inject=[],
            available=[],
            ignored=[_match_to_debug(c) for c in candidates],
            inject_token_total=0,
            thresholds={"high": high, "low": low}
        )
    
    # Truncate context preview
    max_preview = 2000
    context_preview = context[:max_preview]
    if len(context) > max_preview:
        context_preview += "\n... (truncated)"
    
    return DebugSelectResponse(
        all_candidates=[_match_to_debug(c) for c in candidates],
        total_candidates=len(candidates),
        partition=partition_info,
        context_preview=context_preview,
        context_length=len(context),
        config={
            "high_threshold": high,
            "low_threshold": low,
            "inject_budget_tokens": inject_budget,
            "agent_type": agent_type.value,
            "include_zero_scores": request.include_zero_scores
        }
    )


# GET version for browser testing
@router.get("/debug-select")
async def debug_select_skills_get(
    task: str,
    agent_type: str = "coordinator",
    high_threshold: Optional[int] = None,
    low_threshold: Optional[int] = None,
    include_zero_scores: bool = False,
    skills_manager: SkillsManager = Depends(get_skills_manager)
):
    return await debug_select_skills(
        DebugSelectRequest(
            task=task,
            agent_type=agent_type,
            high_threshold=high_threshold,
            low_threshold=low_threshold,
            include_zero_scores=include_zero_scores
        ),
        skills_manager
    )
```

### Step 2: Add Config Endpoints

**File**: `margot-backend/app/routers/skills.py`  
**Location**: After debug endpoint

```python
class SkillsConfigResponse(BaseModel):
    enabled: bool
    coordinator_high_threshold: int
    coordinator_low_threshold: int
    inject_budget_tokens: int


class SkillsConfigUpdate(BaseModel):
    coordinator_high_threshold: Optional[int] = Field(None, ge=0, le=500)
    coordinator_low_threshold: Optional[int] = Field(None, ge=0, le=500)
    inject_budget_tokens: Optional[int] = Field(None, ge=500, le=10000)


@router.get("/config", response_model=SkillsConfigResponse)
async def get_skills_config():
    """Get current skills configuration"""
    return SkillsConfigResponse(
        enabled=settings.enable_skills_v2,
        coordinator_high_threshold=settings.skill_coordinator_high_threshold,
        coordinator_low_threshold=settings.skill_coordinator_low_threshold,
        inject_budget_tokens=settings.skill_inject_budget_tokens
    )


@router.patch("/config", response_model=SkillsConfigResponse)
async def update_skills_config(update: SkillsConfigUpdate):
    """
    Update skills configuration at runtime.
    
    Changes take effect immediately. Does NOT persist across restarts.
    Validates that high_threshold > low_threshold.
    """
    new_high = (update.coordinator_high_threshold 
                if update.coordinator_high_threshold is not None 
                else settings.skill_coordinator_high_threshold)
    new_low = (update.coordinator_low_threshold 
               if update.coordinator_low_threshold is not None 
               else settings.skill_coordinator_low_threshold)
    
    if new_high <= new_low:
        raise HTTPException(
            status_code=400,
            detail=f"high_threshold ({new_high}) must be greater than low_threshold ({new_low})"
        )
    
    if update.coordinator_high_threshold is not None:
        settings.skill_coordinator_high_threshold = update.coordinator_high_threshold
    
    if update.coordinator_low_threshold is not None:
        settings.skill_coordinator_low_threshold = update.coordinator_low_threshold
    
    if update.inject_budget_tokens is not None:
        settings.skill_inject_budget_tokens = update.inject_budget_tokens
    
    logger.info(f"Skills config updated: high={new_high}, low={new_low}")
    
    return await get_skills_config()
```

### Step 3: Update Validation Script

Find the skill validation script and add support for new frontmatter fields:

```python
VALID_FRONTMATTER_FIELDS = {
    # ... existing fields ...
    "force_inject": bool,
    "available_only": bool,
}

def validate_frontmatter(frontmatter: dict) -> List[str]:
    errors = []
    
    # ... existing validation ...
    
    # Validate new boolean fields
    for field in ["force_inject", "available_only"]:
        if field in frontmatter:
            if not isinstance(frontmatter[field], bool):
                errors.append(f"{field} must be a boolean")
    
    # Mutual exclusivity check
    if frontmatter.get("force_inject") and frontmatter.get("available_only"):
        errors.append("force_inject and available_only cannot both be true")
    
    return errors
```

---

## Testing

```bash
# Test debug endpoint with partition info
curl -X POST http://localhost:8000/api/skills/debug-select \
  -H "Content-Type: application/json" \
  -d '{"task": "analyze GA4 traffic for Gate Depot"}'

# Test with include_zero_scores
curl -X POST http://localhost:8000/api/skills/debug-select \
  -H "Content-Type: application/json" \
  -d '{
    "task": "random unrelated message",
    "include_zero_scores": true
  }'

# GET version (browser)
# http://localhost:8000/api/skills/debug-select?task=test&include_zero_scores=true

# Get config
curl http://localhost:8000/api/skills/config

# Update config
curl -X PATCH http://localhost:8000/api/skills/config \
  -H "Content-Type: application/json" \
  -d '{"coordinator_high_threshold": 100}'

# Invalid update (should fail)
curl -X PATCH http://localhost:8000/api/skills/config \
  -H "Content-Type: application/json" \
  -d '{"coordinator_high_threshold": 50, "coordinator_low_threshold": 100}'
```

---

## Success Criteria

- [ ] Debug endpoint at `skills.py:518-632` enhanced with partition info
- [ ] Backward compatible - existing fields preserved
- [ ] `include_zero_scores` flag works
- [ ] GET version available for browser testing
- [ ] Config GET endpoint returns current settings
- [ ] Config PATCH validates before applying
- [ ] Validation script accepts `force_inject` and `available_only`

---

## Next Ticket

**Ticket 06**: Initial Skills - Create SKILL.md files in `skills/`
