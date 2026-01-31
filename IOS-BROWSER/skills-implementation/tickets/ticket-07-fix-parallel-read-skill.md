# Ticket 07: Fix read_skill in Parallel Tool Execution

**Status**: 🟡 Not Started  
**Priority**: P0 - Critical (Blocker)  
**Effort**: 30-45 minutes  
**Dependencies**: Tickets 01-04 complete  
**Created**: 2025-01-30

---

## Problem

`read_skill` calls in parallel tool batches fail silently and fall through to Desktop Commander because:

1. `execute_tools_parallel()` expects `request_context` parameter but the call from `stream_with_tool_calling()` doesn't pass it
2. In parallel mode, `read_skill` falls through to `execute_tool_call()` which doesn't handle it
3. Results in `read_skill` being treated as a Desktop Commander tool (which will error or do nothing useful)

This blocks the primary use case for `read_skill` - the LLM commonly batches tool calls including skill lookups.

---

## Code Anchors

| What | File | Lines |
|------|------|-------|
| Parallel execution call | `app/routers/chat.py` | ~1480-1520 |
| execute_tools_parallel() | `app/routers/chat.py` | ~850-950 |
| handle_read_skill() | `app/routers/chat.py` | ~1515-1526 |
| execute_tool_call() | `app/routers/chat.py` | ~600-800 |
| request_context setup | `app/routers/chat.py` | ~1200-1250 |

---

## Root Cause Analysis

**Current flow (broken):**
```
stream_with_tool_calling()
  ├── tool_calls detected
  ├── if len(tool_calls) > 1 and parallel_enabled:
  │     └── execute_tools_parallel(tool_calls, ...)  # ❌ No request_context!
  │           └── For each tool:
  │                 └── execute_tool_call()  # ❌ Doesn't check read_skill
  │                       └── Falls through to Desktop Commander
  └── else (sequential):
        └── For each tool:
              └── if tool == "read_skill": handle_read_skill()  ✓
              └── else: execute_tool_call()
```

**Required flow (fixed):**
```
stream_with_tool_calling()
  ├── tool_calls detected
  ├── if len(tool_calls) > 1 and parallel_enabled:
  │     └── execute_tools_parallel(tool_calls, request_context, ...)  # ✓ Pass context
  │           └── For each tool:
  │                 └── if tool == "read_skill": handle_read_skill()  # ✓ Intercept
  │                 └── else: execute_tool_call()
  └── else (sequential):
        └── [unchanged]
```

---

## Implementation

### Step 1: Update execute_tools_parallel() Signature

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Find `execute_tools_parallel()` function definition (~line 850)

**Before:**
```python
async def execute_tools_parallel(
    tool_calls: List[ToolCall],
    conversation_id: str,
    # ... other params
) -> List[ToolResult]:
```

**After:**
```python
async def execute_tools_parallel(
    tool_calls: List[ToolCall],
    conversation_id: str,
    request_context: Optional["RequestContext"] = None,  # ADD THIS
    # ... other params
) -> List[ToolResult]:
```

### Step 2: Intercept read_skill in Parallel Execution

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Inside `execute_tools_parallel()`, where individual tools are executed

Find the loop that processes each tool call. Add interception before `execute_tool_call()`:

```python
async def execute_single_tool(tool_call: ToolCall) -> ToolResult:
    function_name = tool_call.function.name
    
    # Intercept read_skill before general execution
    if function_name == "read_skill" and request_context:
        try:
            args = json.loads(tool_call.function.arguments)
            skill_name = args.get("skill_name", "")
            result = await handle_read_skill(skill_name, request_context)
            return ToolResult(
                tool_call_id=tool_call.id,
                name=function_name,
                content=result,
                is_error=False
            )
        except Exception as e:
            logger.error(f"read_skill failed in parallel: {e}")
            return ToolResult(
                tool_call_id=tool_call.id,
                name=function_name,
                content=f"Error loading skill: {str(e)}",
                is_error=True
            )
    
    # Existing execute_tool_call() for other tools
    return await execute_tool_call(tool_call, ...)
```

### Step 3: Pass request_context to execute_tools_parallel()

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Find the call site in `stream_with_tool_calling()` (~line 1480-1520)

**Before:**
```python
if len(tool_calls) > 1 and settings.enable_parallel_tools:
    results = await execute_tools_parallel(
        tool_calls=tool_calls,
        conversation_id=conversation_id,
        # ... other params
    )
```

**After:**
```python
if len(tool_calls) > 1 and settings.enable_parallel_tools:
    results = await execute_tools_parallel(
        tool_calls=tool_calls,
        conversation_id=conversation_id,
        request_context=request_context,  # ADD THIS
        # ... other params
    )
```

### Step 4: Import RequestContext Type (if needed)

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Top of file, imports section

Ensure `RequestContext` is available. It may already be defined in the file or imported.

```python
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from app.services.skills.types import RequestContext
```

---

## Testing

### Manual Test 1: Parallel Batch with read_skill

```python
# Send a message that triggers multiple tool calls including read_skill
# Example: "Search for GA4 reporting guidelines and also check my calendar"

# Expected:
# 1. LLM requests [read_skill("ga4-reporting"), list_gcal_events(...)]
# 2. Both execute in parallel
# 3. read_skill returns skill content (not Desktop Commander error)
# 4. Calendar returns events
```

### Manual Test 2: Sequential Still Works

```python
# Disable parallel tools temporarily
# settings.enable_parallel_tools = False

# Send same message
# Expected: read_skill works via existing sequential path
```

### Unit Test

**File**: `margot-backend/tests/test_parallel_read_skill.py`

```python
import pytest
from unittest.mock import AsyncMock, Mock, patch
from app.routers.chat import execute_tools_parallel

@pytest.mark.asyncio
async def test_read_skill_intercepted_in_parallel():
    """read_skill should be handled, not fall through to Desktop Commander"""
    
    # Mock request_context with available skills
    request_context = Mock()
    request_context.available_skills = {"ga4-reporting"}
    request_context.skills_manager = Mock()
    request_context.skills_manager.get_skill_with_content = Mock(
        return_value={
            "content": "# GA4 Guidelines...",
            "description": "GA4 reporting skill"
        }
    )
    
    # Create tool call for read_skill
    tool_call = Mock()
    tool_call.id = "call_123"
    tool_call.function.name = "read_skill"
    tool_call.function.arguments = '{"skill_name": "ga4-reporting"}'
    
    with patch('app.routers.chat.execute_tool_call') as mock_execute:
        results = await execute_tools_parallel(
            tool_calls=[tool_call],
            conversation_id="test-conv",
            request_context=request_context,
            # ... other required params
        )
    
    # execute_tool_call should NOT be called for read_skill
    assert not mock_execute.called
    
    # Result should contain skill content
    assert len(results) == 1
    assert "GA4 Guidelines" in results[0].content
    assert not results[0].is_error


@pytest.mark.asyncio
async def test_read_skill_without_context_errors_gracefully():
    """read_skill without request_context should error, not crash"""
    
    tool_call = Mock()
    tool_call.id = "call_456"
    tool_call.function.name = "read_skill"
    tool_call.function.arguments = '{"skill_name": "unknown-skill"}'
    
    results = await execute_tools_parallel(
        tool_calls=[tool_call],
        conversation_id="test-conv",
        request_context=None,  # No context
        # ... other required params
    )
    
    # Should return error result, not crash
    assert len(results) == 1
    assert results[0].is_error
```

---

## Verification Checklist

- [ ] `execute_tools_parallel()` accepts `request_context` parameter
- [ ] `read_skill` intercepted before `execute_tool_call()` in parallel path
- [ ] Call site passes `request_context` to `execute_tools_parallel()`
- [ ] Graceful error handling if `request_context` is None
- [ ] Sequential path still works (regression test)
- [ ] Parallel batch with mixed tools (read_skill + others) works

---

## Rollback Plan

If issues arise:
1. Set `settings.enable_parallel_tools = False` to force sequential execution
2. Sequential path already handles `read_skill` correctly
3. No schema changes, so rollback is just code revert

---

## Notes

- This is the highest-priority bug - blocks `read_skill` in common usage patterns
- LLMs frequently batch tool calls, so parallel execution is the default path
- Desktop Commander fallback produces confusing errors for users
