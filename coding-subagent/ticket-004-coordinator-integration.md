# Ticket 004: Coordinator Integration - Auto-Delegation to Coding Subagent

**Status**: 🟡 Not Started  
**Priority**: P1 - High  
**Effort**: 2 days  
**Dependencies**: Ticket 002 (Subagent Core), Ticket 003 (Direct UI)  
**Updated**: 2025-11-23

---

## Objective

Enable the Coordinator Agent (Grok 4.1 Fast) to automatically detect coding tasks and delegate them to the Coding Subagent (MiniMax-M2), with seamless result synthesis and user communication.

---

## Business Value

- **Automatic Routing**: Users don't need to manually switch modes
- **Best Tool for Job**: Coding tasks go to coding expert
- **Transparent Delegation**: User sees what's happening
- **Cost Optimization**: Use free Grok for coordination, paid MiniMax only for coding
- **Quality**: Coding specialist produces better code than generalist

---

## Technical Specifications

### Decision Flow

```
User: "Create a React component for user login"
  ↓
Coordinator (Grok 4.1 Fast)
  ↓
Detects: Coding task (create, refactor, fix, etc.)
  ↓
Delegates to: Coding Subagent (MiniMax-M2)
  ↓
Coding Subagent: Executes with RAG + tools
  ↓
Coordinator: Synthesizes results for user
  ↓
User: Sees final code + explanation
```

### Coding Task Detection Patterns

**Triggers** (delegate to Coding Subagent):
- **Creation**: "create/build/make a component/feature/endpoint/function"
- **Modification**: "refactor/update/modify/change this code"
- **Debugging**: "fix the bug/error in...", "why is this not working"
- **Testing**: "write tests for...", "add test coverage"
- **Code Review**: "review this code", "improve this implementation"
- **Architecture**: "design the structure for...", "plan the implementation"

**Anti-Triggers** (keep with Coordinator):
- **Questions**: "how do I...", "what is...", "explain..."
- **Research**: "find examples of...", "compare frameworks"
- **General Chat**: Conversational queries without code action
- **Data Analysis**: Analytics, reports, calculations
- **File Operations**: Simple read/list without code generation

---

## Implementation Steps

### Phase 1: Enhanced Coordinator Prompt

**File**: `prompts/coordinator.txt` (additions)

```markdown
## Coding Task Delegation

You have access to a specialized Coding Subagent (MiniMax-M2) that excels at:
- Code generation and refactoring
- Multi-file modifications
- Test generation
- Bug fixing and debugging
- Architecture design

### When to Delegate to Coding Subagent

Delegate when the user requests:

**Code Creation**:
- "Create/build/make a [component/feature/endpoint/function/class]"
- "Generate code for..."
- "Write a [script/module/service]"

**Code Modification**:
- "Refactor [file/function/class]"
- "Update/modify/change this code"
- "Improve the [implementation/structure]"
- "Optimize [performance/readability]"

**Debugging**:
- "Fix the bug/error in..."
- "Why is this not working?"
- "Debug this [code/function]"

**Testing**:
- "Write tests for..."
- "Add test coverage to..."
- "Create unit/integration tests"

**Code Review**:
- "Review this code"
- "Check this implementation"
- "Suggest improvements"

### How to Delegate

When you detect a coding task:

1. **Acknowledge the task**:
   "I'll use our coding specialist to help with that."

2. **Call the coding subagent tool**:
   ```
   execute_coding_task(
     task="[clear description of what to build]",
     context={
       "file_paths": ["..."],
       "requirements": ["..."],
       "language": "python|typescript|...",
       "framework": "fastapi|react|..."
     }
   )
   ```

3. **Synthesize the results**:
   - Explain what was done
   - Show key code snippets
   - Highlight important decisions
   - Provide file paths for full code

### When NOT to Delegate

Keep these tasks yourself:
- Explanatory questions ("how do I...", "what is...")
- Research queries ("find examples of...")
- General conversation
- Data analysis and reports
- Simple file operations (read, list)
- Web searches

### Example Delegation

**User**: "Create a FastAPI endpoint for user authentication"

**Your Response**:
"I'll use our coding specialist to build that for you."

[Call execute_coding_task with clear requirements]

**After Tool Execution**:
"I've created a complete authentication endpoint with the following features:
- JWT token generation
- Password hashing with bcrypt
- Login and registration endpoints
- Proper error handling

The implementation is in `app/routers/auth.py` and includes:
[show key code snippet]

Tests have been generated in `tests/test_auth.py`."

### Important Notes

- **Always delegate complex coding** - don't try to generate code yourself
- **Provide clear context** - include file paths, requirements, constraints
- **Synthesize results** - translate technical details for the user
- **Show what was done** - list files created/modified
```

### Phase 2: New Tool Definition

**File**: `app/routers/chat.py` (update)

```python
# Add to TOOL_DEFINITIONS
{
    "type": "function",
    "function": {
        "name": "execute_coding_task",
        "description": (
            "Delegate a coding task to the specialized Coding Subagent (MiniMax-M2). "
            "Use for code generation, refactoring, bug fixing, and test writing. "
            "DO NOT use for explanatory questions or research."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "Clear description of the coding task"
                },
                "context": {
                    "type": "object",
                    "description": "Additional context",
                    "properties": {
                        "file_paths": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Relevant file paths"
                        },
                        "requirements": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Specific requirements or constraints"
                        },
                        "language": {
                            "type": "string",
                            "description": "Target programming language"
                        },
                        "framework": {
                            "type": "string",
                            "description": "Target framework (fastapi, react, etc.)"
                        }
                    }
                },
                "include_tests": {
                    "type": "boolean",
                    "description": "Whether to generate tests",
                    "default": True
                }
            },
            "required": ["task"]
        }
    }
}
```

### Phase 3: Tool Implementation

**File**: `app/routers/chat.py` (update TOOL_FUNCTIONS)

```python
async def execute_coding_task_tool(
    task: str,
    context: Optional[Dict[str, Any]] = None,
    include_tests: bool = True,
    **kwargs
) -> Dict[str, Any]:
    """
    Execute coding task via Coding Subagent.
    
    This is called by the Coordinator when it detects a coding task.
    Results are returned to Coordinator for synthesis.
    
    Args:
        task: Coding task description
        context: Additional context (file paths, requirements, etc.)
        include_tests: Whether to generate tests
    
    Returns:
        Dict with execution results
    """
    from app.services.coding_agent import CodingAgent
    from app.models.coding_task import CodingTaskRequest
    
    logger.info(f"[COORDINATOR] Delegating coding task: {task[:100]}...")
    
    agent = CodingAgent()
    
    # Get user_id from context
    user_id = kwargs.get("user_id", "default-user")
    
    # Build request
    request = CodingTaskRequest(
        task=task,
        user_id=user_id,
        context=context or {},
        include_tests=include_tests,
        language=context.get("language") if context else None,
        framework=context.get("framework") if context else None
    )
    
    # Execute task
    db = kwargs.get("db")
    response = await agent.execute_coding_task(db, request)
    
    # Format results for Coordinator
    result = {
        "success": response.status == "completed",
        "status": response.status,
        "summary": response.summary,
        "files_created": response.files_created,
        "files_modified": response.files_modified,
        "tests_generated": response.tests_generated,
        "iterations": response.iterations,
        "reasoning_trace": response.reasoning_trace[:3],  # First 3 steps
        "execution_time_ms": response.execution_time_ms
    }
    
    if response.error:
        result["error"] = response.error
    
    logger.info(
        f"[COORDINATOR] Coding task completed: "
        f"{len(response.files_created)} created, "
        f"{len(response.files_modified)} modified"
    )
    
    return result

# Add to TOOL_FUNCTIONS
TOOL_FUNCTIONS["execute_coding_task"] = execute_coding_task_tool
```

### Phase 4: Status Updates During Delegation

**File**: `app/routers/chat.py` (update streaming)

```python
# In stream_chat function, when executing execute_coding_task:

elif tool_name == "execute_coding_task":
    # Show delegation status
    yield emit_status(
        "delegating",
        "Routing to coding specialist (MiniMax-M2)..."
    )
    
    result = await tool_func(**tool_args, db=db, user_id=user_id)
    
    # Show completion
    if result.get("success"):
        yield emit_status(
            "completed",
            f"Code generation complete: "
            f"{len(result.get('files_created', []))} files created"
        )
    else:
        yield emit_status(
            "error",
            f"Coding task failed: {result.get('error', 'Unknown error')}"
        )
```

### Phase 5: Result Synthesis Template

**File**: `prompts/coordinator.txt` (additions)

```markdown
## Synthesizing Coding Subagent Results

When the execute_coding_task tool returns, synthesize results for the user:

### Structure Your Response:

1. **Overview** (1-2 sentences):
   "I've created [what was built] with [key features]."

2. **Files Changed** (bullet list):
   - Created: [file paths]
   - Modified: [file paths]
   - Tests: [test file paths]

3. **Key Implementation Details** (2-3 points):
   - Important architectural decisions
   - Notable patterns or techniques used
   - Security/performance considerations

4. **Code Preview** (optional, if helpful):
   Show 10-20 lines of the most important code with markdown formatting.

5. **Next Steps** (if appropriate):
   - How to test the code
   - Integration requirements
   - Potential improvements

### Example Synthesis:

"I've created a complete user authentication system with JWT tokens and password hashing.

**Files Changed:**
- Created: `app/routers/auth.py` (authentication endpoints)
- Created: `app/services/auth_service.py` (business logic)
- Created: `tests/test_auth.py` (comprehensive tests)
- Modified: `app/main.py` (registered auth router)

**Key Features:**
- Secure password hashing using bcrypt
- JWT token generation and validation
- Login and registration endpoints with proper validation
- Comprehensive error handling

The implementation follows FastAPI best practices and includes full test coverage."

### Important:
- **Be concise** - users want results, not essays
- **Show files** - always list what was created/modified
- **Explain decisions** - highlight important choices made
- **Offer help** - ask if they want modifications or explanations
```

---

## Testing Requirements

### Unit Tests

**File**: `tests/test_coordinator_delegation.py`

```python
@pytest.mark.asyncio
async def test_coding_task_detection(db):
    """Test that coordinator detects coding tasks"""
    
    coding_queries = [
        "Create a React component for login",
        "Fix the bug in authentication",
        "Write tests for the user service",
        "Refactor the database connection code"
    ]
    
    for query in coding_queries:
        # Mock coordinator response
        # Verify execute_coding_task tool is called
        pass

@pytest.mark.asyncio
async def test_non_coding_task_handling(db):
    """Test that coordinator keeps non-coding tasks"""
    
    non_coding_queries = [
        "How do I use FastAPI?",
        "What's the difference between REST and GraphQL?",
        "Show me Gate Depot revenue",
        "Search for Python best practices"
    ]
    
    for query in non_coding_queries:
        # Mock coordinator response
        # Verify execute_coding_task is NOT called
        pass

@pytest.mark.asyncio
async def test_delegation_result_synthesis(db):
    """Test coordinator synthesizes coding results well"""
    
    mock_result = {
        "success": True,
        "files_created": ["app/routers/auth.py"],
        "files_modified": ["app/main.py"],
        "tests_generated": ["tests/test_auth.py"],
        "summary": "Authentication system created"
    }
    
    # Verify coordinator produces user-friendly summary
    pass
```

### Integration Tests

```bash
# Test full delegation flow
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Create a FastAPI endpoint for user registration",
    "user_id": "test-user"
  }'

# Expected:
# 1. Status: "delegating"
# 2. Status: "completed"
# 3. Content: Synthesized results with file list
```

---

## Success Criteria

✅ **Task Detection**:
- Coding tasks detected correctly (>90% accuracy)
- Non-coding tasks stay with coordinator (>95% accuracy)
- Clear triggers documented

✅ **Delegation**:
- execute_coding_task tool working
- Context passed correctly
- Results returned to coordinator

✅ **Synthesis**:
- User-friendly result summaries
- File lists always shown
- Code snippets when helpful
- Clear next steps

✅ **Status Updates**:
- "Delegating" status visible
- "Completed" with file count
- Errors handled gracefully

✅ **Performance**:
- Delegation overhead: <500ms
- Total time: Similar to direct coding mode
- Token efficiency: No double processing

---

## Rollback Plan

```bash
# Revert coordinator prompt
git checkout HEAD -- prompts/coordinator.txt

# Remove tool function
# (Comment out in TOOL_FUNCTIONS/TOOL_DEFINITIONS)

# Restart server
supervisorctl restart margot-backend
```

---

## Edge Cases

**Multiple Coding Tasks in One Query**:
```
User: "Create a login component and write tests for it"
→ Single execute_coding_task with comprehensive instructions
```

**Hybrid Query (Coding + Non-Coding)**:
```
User: "Research authentication methods and implement the best one"
→ 1. Web search for research
→ 2. Synthesize findings
→ 3. execute_coding_task for implementation
```

**Clarification Needed**:
```
User: "Fix the bug"
Coordinator: "I'd be happy to help! Could you provide:
- Which file has the bug?
- What error are you seeing?
- What should the expected behavior be?"
```

**Tool Integration**:
```
User: "Create a component and then add it to the main app"
→ execute_coding_task creates component
→ Coordinator uses Desktop Commander to integrate
```

---

## Monitoring

### Metrics to Track

```python
# Add to admin endpoint
@router.get("/api/admin/coding-delegation-stats")
async def get_delegation_stats(db: asyncpg.Connection = Depends(get_db)):
    """Get coding task delegation statistics"""
    
    stats = await db.fetchrow("""
        SELECT 
            COUNT(*) FILTER (
                WHERE metadata->>'delegated_to_coding' = 'true'
            ) as total_delegations,
            AVG(
                (metadata->>'execution_time_ms')::int
            ) FILTER (
                WHERE metadata->>'delegated_to_coding' = 'true'
            ) as avg_execution_time_ms,
            COUNT(*) FILTER (
                WHERE metadata->>'coding_task_success' = 'true'
            ) as successful_tasks
        FROM messages
        WHERE role = 'assistant'
            AND created_at > NOW() - INTERVAL '7 days'
    """)
    
    return {
        "period": "last_7_days",
        "total_delegations": stats["total_delegations"],
        "avg_execution_time_ms": stats["avg_execution_time_ms"],
        "successful_tasks": stats["successful_tasks"],
        "success_rate": (
            stats["successful_tasks"] / stats["total_delegations"] * 100
            if stats["total_delegations"] > 0
            else 0
        )
    }
```

---

## Next Steps

After completing this ticket:
- **Ticket 005**: Ingest best practices corpus
- **Ticket 006**: End-to-end testing and validation
- Monitor delegation accuracy and adjust triggers