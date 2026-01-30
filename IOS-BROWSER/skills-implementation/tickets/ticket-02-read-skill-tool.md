# Ticket 02: Read Skill Tool (REVISED v3)

**Status**: 🟡 Not Started  
**Priority**: P0 - Critical (Foundation)  
**Effort**: 2-3 hours  
**Dependencies**: Ticket 01 (partition_skills)  
**Updated**: 2025-01-30 (v3 - line anchors)

---

## Objective

Add a `read_skill` tool that allows the coordinator to load full content of skills listed in `<available_skills>`. 

**Key finding**: `execute_tool_call()` doesn't have request context. Intercept BEFORE it in the tool loop.

---

## Code Anchors

| What | File | Lines |
|------|------|-------|
| MCP tool definitions | `app/mcp/tool_definitions.py` | 664-701 |
| MCP tool router | `app/mcp/tool_router.py` | 320-351 |
| execute_tool_call() | `app/routers/chat.py` | 934-1040 |
| **Tool loop (INTERCEPT HERE)** | `app/routers/chat.py` | 1515-1526 |
| Tool cache build | `app/routers/chat.py` | 401-510 |

---

## Critical Finding: execute_tool_call() Signature

```python
# From chat.py:934-940
async def execute_tool_call(
    function_name: str, 
    arguments: dict, 
    user_query: str = "", 
    user_id: Optional[str] = None, 
    connection_id: Optional[str] = None
) -> dict
```

**Problem**: No request context parameter. Can't pass `available_skills` list.

**Solution**: Intercept `read_skill` BEFORE `execute_tool_call()` in the tool loop at `chat.py:1515-1526`.

---

## Implementation

### Step 1: Add Tool Definition

**File**: `margot-backend/app/mcp/tool_definitions.py`  
**Location**: Near line 664 (with other skill tools in `get_skill_tools()`)

```python
READ_SKILL_TOOL = {
    "type": "function",
    "function": {
        "name": "read_skill",
        "description": (
            "Load a skill's full instructions to help with the current task. "
            "Only skills listed in <available_skills> can be read. "
            "Reading relevant skills before starting work produces better results."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "Name of the skill to read (must be in <available_skills>)"
                }
            },
            "required": ["skill_name"]
        }
    }
}


def get_skill_tools() -> List[dict]:
    """Return skill-related tools including read_skill"""
    return [
        # ... existing load_skill, list_skills ...
        READ_SKILL_TOOL,
    ]
```

### Step 2: Add to Tool Cache

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Inside `initialize_tools_cache()` at lines 401-510

Find where tools are assembled and add:

```python
def initialize_tools_cache():
    """Build cached list of tools for coordinator"""
    tools = []
    
    # ... existing: search, DC, GitHub, GCloud, Knowledge, Browser ...
    
    # Add read_skill tool (always present, guarded at runtime)
    from app.mcp.tool_definitions import READ_SKILL_TOOL
    tools.append(READ_SKILL_TOOL)
    
    return tools
```

### Step 3: Add Request Context Class

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Near top with other dataclasses

```python
from dataclasses import dataclass, field
from typing import List, Optional

@dataclass
class ChatRequestContext:
    """Per-request context for a single chat turn."""
    conversation_id: str
    user_id: Optional[str] = None
    
    # Skills V2 context
    available_skills: List[str] = field(default_factory=list)
    skills_read: List[str] = field(default_factory=list)
    partitioned_skills: Optional["PartitionedSkills"] = None
    
    def set_skills_context(self, partitioned: "PartitionedSkills") -> None:
        self.partitioned_skills = partitioned
        self.available_skills = partitioned.available_names
    
    def record_skill_read(self, skill_name: str) -> None:
        if skill_name not in self.skills_read:
            self.skills_read.append(skill_name)
```

### Step 4: Add handle_read_skill Function

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Near other helper functions

```python
async def handle_read_skill(
    skill_name: str,
    available_skills: List[str],
    skills_manager: "SkillsManager"
) -> dict:
    """
    Handle read_skill tool call with request-scoped validation.
    
    Called from tool loop BEFORE execute_tool_call().
    """
    # Guard: skill must be in available list
    if not available_skills:
        return {
            "success": False,
            "error": "No skills are currently available to read. Skills must be listed in <available_skills>."
        }
    
    if skill_name not in available_skills:
        return {
            "success": False,
            "error": (
                f"Skill '{skill_name}' is not in the available skills list. "
                f"Available skills: {', '.join(available_skills)}"
            )
        }
    
    try:
        content = skills_manager.get_skill_content(skill_name)
        
        if not content:
            return {
                "success": False,
                "error": f"Skill '{skill_name}' not found"
            }
        
        skill_meta = skills_manager.get_skill(skill_name)
        
        return {
            "success": True,
            "skill_name": skill_name,
            "description": skill_meta.description if skill_meta else "",
            "content": content,
        }
        
    except Exception as e:
        logger.exception(f"Error reading skill {skill_name}")
        return {
            "success": False,
            "error": f"Failed to read skill: {str(e)}"
        }
```

### Step 5: Intercept in Tool Loop

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Lines 1515-1526 (tool-call loop, BEFORE execute_tool_call)

Find the pattern that looks like:

```python
# Around line 1515-1526
result = await execute_tool_call(
    function_name=tool_call.function.name,
    arguments=arguments,
    user_query=user_query,
    user_id=user_id,
    connection_id=connection_id
)
```

**Replace with:**

```python
# Handle read_skill with request-scoped available list
if tool_call.function.name == "read_skill":
    result = await handle_read_skill(
        skill_name=arguments.get("skill_name", ""),
        available_skills=request_context.available_skills,
        skills_manager=skills_manager
    )
    # Track successful reads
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

### Step 6: Thread Request Context to Tool Loop

The tool loop at `chat.py:1515-1526` is inside `stream_with_tool_calling()` at line 1238+. You'll need to:

1. Create `request_context` in main handler (before chat.py:3095)
2. Add parameter to `stream_with_tool_calling()`
3. Pass it through to tool loop

**In main handler (near line 3095):**
```python
# Create request context
request_context = ChatRequestContext(
    conversation_id=conversation_id,
    user_id=user_id
)

# ... skills prep happens here (Ticket 04) ...

# Pass to stream_with_tool_calling
async for chunk in stream_with_tool_calling(
    ...,
    request_context=request_context,  # NEW
    skills_manager=skills_manager,    # NEW
):
    yield chunk
```

**Update stream_with_tool_calling signature (at line 1238):**
```python
async def stream_with_tool_calling(
    ...,
    request_context: Optional[ChatRequestContext] = None,
    skills_manager: Optional["SkillsManager"] = None,
):
```

---

## Testing

**File**: `margot-backend/tests/test_read_skill_tool.py`

```python
import pytest
from unittest.mock import Mock, AsyncMock
from app.routers.chat import handle_read_skill, ChatRequestContext


class TestHandleReadSkill:
    
    @pytest.fixture
    def mock_skills_manager(self):
        manager = Mock()
        manager.get_skill_content = Mock(return_value="# Skill Content\n\nFull instructions...")
        manager.get_skill = Mock(return_value=Mock(description="Test skill"))
        return manager
    
    @pytest.mark.asyncio
    async def test_read_available_skill(self, mock_skills_manager):
        result = await handle_read_skill(
            skill_name="test-skill",
            available_skills=["test-skill", "other-skill"],
            skills_manager=mock_skills_manager
        )
        
        assert result["success"] is True
        assert result["skill_name"] == "test-skill"
        assert "Skill Content" in result["content"]
    
    @pytest.mark.asyncio
    async def test_reject_skill_not_in_list(self, mock_skills_manager):
        result = await handle_read_skill(
            skill_name="not-allowed",
            available_skills=["allowed-skill"],
            skills_manager=mock_skills_manager
        )
        
        assert result["success"] is False
        assert "not in the available skills list" in result["error"]
    
    @pytest.mark.asyncio
    async def test_reject_when_no_skills_available(self, mock_skills_manager):
        result = await handle_read_skill(
            skill_name="any-skill",
            available_skills=[],
            skills_manager=mock_skills_manager
        )
        
        assert result["success"] is False
        assert "No skills are currently available" in result["error"]


class TestChatRequestContext:
    
    def test_set_skills_context(self):
        ctx = ChatRequestContext(conversation_id="test-123")
        
        mock_partitioned = Mock()
        mock_partitioned.available_names = ["skill-1", "skill-2"]
        
        ctx.set_skills_context(mock_partitioned)
        
        assert ctx.available_skills == ["skill-1", "skill-2"]
    
    def test_record_skill_read_deduplicates(self):
        ctx = ChatRequestContext(conversation_id="test-123")
        
        ctx.record_skill_read("skill-1")
        ctx.record_skill_read("skill-1")  # Duplicate
        ctx.record_skill_read("skill-2")
        
        assert ctx.skills_read == ["skill-1", "skill-2"]
```

---

## Success Criteria

- [ ] `READ_SKILL_TOOL` added to `tool_definitions.py:664+`
- [ ] Tool added to `initialize_tools_cache()` at `chat.py:401-510`
- [ ] `ChatRequestContext` class added to `chat.py`
- [ ] `handle_read_skill()` function added to `chat.py`
- [ ] Tool loop at `chat.py:1515-1526` intercepts `read_skill` before `execute_tool_call()`
- [ ] Request context threaded to tool loop via `stream_with_tool_calling()`
- [ ] All unit tests pass

---

## Next Ticket

**Ticket 03**: Prompt Builder - Append to `inject_memory_context()` at `chat.py:1805-1808`
