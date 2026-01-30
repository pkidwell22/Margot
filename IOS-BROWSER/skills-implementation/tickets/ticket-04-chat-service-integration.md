# Ticket 04: Chat Router Integration (REVISED v3)

**Status**: 🟡 Not Started  
**Priority**: P0 - Critical (Glue Layer)  
**Effort**: 3-4 hours  
**Dependencies**: Tickets 01, 02, 03  
**Updated**: 2025-01-30 (v3 - line anchors)

---

## Objective

Wire up skill scoring, partitioning, and context injection in `app/routers/chat.py`. This connects all previous tickets into a working system.

---

## Code Anchors

| What | File | Lines |
|------|------|-------|
| Main endpoint | `app/routers/chat.py` | 2251 |
| **inject_memory_context() call** | `app/routers/chat.py` | 3095-3102 |
| inject_memory_context() def | `app/routers/chat.py` | 1763-1824 |
| context_content build | `app/routers/chat.py` | 1805-1808 |
| stream_with_tool_calling() | `app/routers/chat.py` | 1238+ |
| Tool loop | `app/routers/chat.py` | 1451-1620 |
| **Tool intercept point** | `app/routers/chat.py` | 1515-1526 |
| Tool cache build | `app/routers/chat.py` | 401-510 |
| Config | `app/config.py` | 120-123 |

---

## Integration Flow

```
@router.post("/completions") at line 2251
        │
        ▼
┌─────────────────────────────────────┐
│  1. Create ChatRequestContext       │  Before line 3095
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  2. prepare_skills_for_request()    │  Before line 3095
│     - score_all_candidates()        │
│     - partition_skills()            │
│     - Set request_context.available │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  3. build_skill_context()           │  Before line 3095
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  4. inject_memory_context()         │  At line 3095-3102
│     (with skill_context param)      │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  5. stream_with_tool_calling()      │  At line 1238+
│     (with request_context param)    │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│  6. Tool loop at 1515-1526          │
│     - Intercept read_skill          │
│     - Track skills_read             │
└─────────────────────────────────────┘
```

---

## Implementation

### Step 1: Add Config Settings

**File**: `margot-backend/app/config.py`  
**Location**: Near line 120-123 (with existing skills settings)

```python
class Settings(BaseSettings):
    # ... existing settings ...
    
    # Skills V2 settings (near enable_skills_v2 at line 120)
    enable_skills_v2: bool = False
    skill_coordinator_high_threshold: int = 120
    skill_coordinator_low_threshold: int = 60
    skill_inject_budget_tokens: int = 3000
```

### Step 2: Add Skills Prep Function

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Add near other helper functions

```python
from app.config import settings
from app.services.skills_selector import score_all_candidates, partition_skills
from app.services.skills.prompt_builder import build_skill_context
from app.services.skills.types import AgentType


async def prepare_skills_for_request(
    user_message: str,
    skills_manager: "SkillsManager",
    request_context: "ChatRequestContext"
) -> str:
    """
    Prepare skills for a chat request.
    
    Returns skill context string for dynamic context.
    Returns empty string if skills disabled or no relevant skills.
    """
    if not settings.enable_skills_v2:
        return ""
    
    try:
        # Step 1: Score ALL candidates
        candidates = score_all_candidates(
            task=user_message,
            agent_type=AgentType.COORDINATOR,
            skills_manager=skills_manager,
            include_zero_scores=False
        )
        
        if not candidates:
            return ""
        
        # Step 2: Partition into tiers
        partitioned = partition_skills(
            candidates=candidates,
            agent_type=AgentType.COORDINATOR,
            skills_manager=skills_manager,
            high_threshold=settings.skill_coordinator_high_threshold,
            low_threshold=settings.skill_coordinator_low_threshold,
            inject_budget_tokens=settings.skill_inject_budget_tokens
        )
        
        # Step 3: Update request context
        request_context.set_skills_context(partitioned)
        
        # Log selection
        logger.info(
            f"Skills prepared - inject: {partitioned.inject_names}, "
            f"available: {partitioned.available_names}, "
            f"inject_tokens: {partitioned.inject_token_total}"
        )
        
        # Step 4: Build context string
        return build_skill_context(partitioned)
        
    except Exception as e:
        logger.exception("Error preparing skills, continuing without")
        return ""
```

### Step 3: Wire Up Main Handler

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Before line 3095 (before inject_memory_context() call)

Find the section before `inject_memory_context()` is called and add:

```python
# Create request-scoped context
request_context = ChatRequestContext(
    conversation_id=conversation_id,
    user_id=user_id
)

# Prepare skills (returns context string or "")
skill_context = await prepare_skills_for_request(
    user_message=user_message,  # The user's message
    skills_manager=skills_manager,
    request_context=request_context
)

# ... then inject_memory_context() at line 3095-3102 ...
```

### Step 4: Update inject_memory_context() Call

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Lines 3095-3102

```python
# Original call (around line 3095-3102)
messages = await inject_memory_context(
    messages=messages,
    user_id=user_id,
    conversation_id=conversation_id,
    # ... other existing params ...
)

# Updated call
messages = await inject_memory_context(
    messages=messages,
    user_id=user_id,
    conversation_id=conversation_id,
    # ... other existing params ...
    skill_context=skill_context,  # NEW - from prepare_skills_for_request
)
```

### Step 5: Update stream_with_tool_calling() Signature

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Line 1238+

Add request context and skills manager parameters:

```python
async def stream_with_tool_calling(
    # ... existing params ...
    request_context: Optional["ChatRequestContext"] = None,
    skills_manager: Optional["SkillsManager"] = None,
):
    """Stream response with tool calling support."""
    # ... existing implementation ...
```

### Step 6: Pass Context to stream_with_tool_calling()

Find where `stream_with_tool_calling()` is called (after inject_memory_context) and add:

```python
async for chunk in stream_with_tool_calling(
    # ... existing args ...
    request_context=request_context,
    skills_manager=skills_manager,
):
    yield chunk
```

### Step 7: Intercept read_skill in Tool Loop

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Lines 1515-1526

In the tool loop, before `execute_tool_call()`:

```python
# Find the existing pattern:
# result = await execute_tool_call(
#     function_name=tool_call.function.name,
#     arguments=arguments,
#     ...
# )

# Replace with:
if tool_call.function.name == "read_skill" and request_context:
    result = await handle_read_skill(
        skill_name=arguments.get("skill_name", ""),
        available_skills=request_context.available_skills,
        skills_manager=skills_manager
    )
    if result.get("success"):
        request_context.record_skill_read(arguments["skill_name"])
        logger.info(f"Coordinator read skill: {arguments['skill_name']}")
else:
    result = await execute_tool_call(
        function_name=tool_call.function.name,
        arguments=arguments,
        user_query=user_query,
        user_id=user_id,
        connection_id=connection_id
    )
```

### Step 8: Log Skill Usage at End

After streaming completes, log skill metadata:

```python
# At end of request handling
if request_context and request_context.partitioned_skills:
    from app.services.skills.prompt_builder import build_skill_metadata_for_response
    skill_metadata = build_skill_metadata_for_response(
        request_context.partitioned_skills,
        skills_read=request_context.skills_read
    )
    logger.info(f"Skill usage: {skill_metadata}")
```

---

## Dependency Injection

Need to ensure `skills_manager` is available in the handler. Options:

**Option A: FastAPI Dependency**
```python
from app.services.skills_manager import get_skills_manager

@router.post("/completions")
async def completions(
    request: ChatRequest,
    skills_manager: SkillsManager = Depends(get_skills_manager),
    # ... other deps ...
):
```

**Option B: Import from singleton**
```python
from app.services.skills_manager import skills_manager
```

Check how other services are injected in chat.py and follow the same pattern.

---

## Testing

### Manual Testing

```bash
# 1. Enable skills
export ENABLE_SKILLS_V2=true

# 2. Test chat endpoint
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages": [{"role": "user", "content": "pull GA4 data for Gate Depot"}]}'

# 3. Check logs for:
# - "Skills prepared - inject: [...], available: [...]"
# - "Coordinator read skill: ..." (if model calls read_skill)
# - "Skill usage: {...}" at end
```

### Integration Test

**File**: `margot-backend/tests/test_chat_skills_integration.py`

```python
import pytest
from unittest.mock import Mock, patch, AsyncMock


class TestPrepareSkillsForRequest:
    
    @patch('app.routers.chat.settings')
    @pytest.mark.asyncio
    async def test_disabled_returns_empty(self, mock_settings):
        mock_settings.enable_skills_v2 = False
        
        from app.routers.chat import prepare_skills_for_request, ChatRequestContext
        
        result = await prepare_skills_for_request(
            user_message="test",
            skills_manager=Mock(),
            request_context=ChatRequestContext(conversation_id="test")
        )
        
        assert result == ""
    
    @patch('app.routers.chat.settings')
    @patch('app.routers.chat.score_all_candidates')
    @patch('app.routers.chat.partition_skills')
    @patch('app.routers.chat.build_skill_context')
    @pytest.mark.asyncio
    async def test_enabled_builds_context(
        self, mock_build, mock_partition, mock_score, mock_settings
    ):
        mock_settings.enable_skills_v2 = True
        mock_settings.skill_coordinator_high_threshold = 120
        mock_settings.skill_coordinator_low_threshold = 60
        mock_settings.skill_inject_budget_tokens = 3000
        
        mock_score.return_value = [Mock()]
        mock_partition.return_value = Mock(
            inject_names=["active"],
            available_names=["available"],
            inject_token_total=500
        )
        mock_build.return_value = "<active_skills>...</active_skills>"
        
        from app.routers.chat import prepare_skills_for_request, ChatRequestContext
        
        request_context = ChatRequestContext(conversation_id="test")
        
        result = await prepare_skills_for_request(
            user_message="analyze GA4 data",
            skills_manager=Mock(),
            request_context=request_context
        )
        
        assert "<active_skills>" in result
        assert request_context.available_skills == ["available"]
```

---

## Success Criteria

- [ ] Config settings added to `config.py:120+`
- [ ] `prepare_skills_for_request()` added to `chat.py`
- [ ] `ChatRequestContext` created before line 3095
- [ ] `skill_context` passed to `inject_memory_context()` at line 3095
- [ ] `request_context` and `skills_manager` passed to `stream_with_tool_calling()`
- [ ] Tool loop at 1515-1526 intercepts `read_skill`
- [ ] Skill metadata logged at request end
- [ ] Feature flag gates all functionality
- [ ] Errors don't break chat (graceful degradation)
- [ ] All tests pass

---

## Rollback Plan

```bash
# Disable feature flag
export ENABLE_SKILLS_V2=false
```

---

## Next Ticket

**Ticket 05**: Threshold Config & Debug - Enhance `skills.py:518-632`
