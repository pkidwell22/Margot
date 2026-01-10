# Ticket 006: End-to-End Testing & Validation

**Status**: 🟡 Not Started  
**Priority**: P0 - Critical  
**Effort**: 2-3 days  
**Dependencies**: All previous tickets (001-005)  
**Updated**: 2025-11-23

---

## Objective

Comprehensive end-to-end testing of the entire Coding Subagent system including RAG retrieval, reasoning preservation, tool execution, coordinator delegation, and direct user interface to ensure production readiness.

---

## Business Value

- **Quality Assurance**: Validate all components work together correctly
- **Regression Prevention**: Catch breaking changes early
- **Performance Validation**: Ensure system meets latency/quality targets
- **Documentation**: Test cases serve as usage examples
- **Confidence**: Ship to production with certainty

---

## Test Scenarios

### Scenario 1: Direct Coding Mode - Simple Component

**Objective**: Test direct chat with Coding Subagent via UI

**Setup**:
```
User switches to Coding Mode (💻)
```

**Test Case**:
```
User: "Create a React button component with hover effects"

Expected Flow:
1. Request routes to /api/coding-chat
2. RAG retrieves React patterns
3. MiniMax-M2 generates code with reasoning
4. Reasoning blocks displayed in UI
5. Code written to file
6. Tests generated

Validation:
- Reasoning blocks collapsible/expandable
- Code follows React best practices
- TypeScript types included
- Component is functional
- Tests cover basic behavior
```

**Success Criteria**:
- ✅ Component created in <15s
- ✅ 2-3 reasoning blocks shown
- ✅ Code quality: No linting errors
- ✅ Tests pass

### Scenario 2: Coordinator Delegation - FastAPI Endpoint

**Objective**: Test automatic delegation from main chat

**Setup**:
```
User in Main Chat (💬) with Grok
```

**Test Case**:
```
User: "Create a FastAPI endpoint to get user profile by ID"

Expected Flow:
1. Grok detects coding task
2. Status: "Routing to coding specialist..."
3. execute_coding_task tool called
4. MiniMax-M2 generates code
5. Grok synthesizes results for user

Validation:
- Delegation detected automatically
- RAG retrieves FastAPI patterns
- Endpoint follows REST conventions
- Error handling included
- Pydantic models defined
- Tests generated
```

**Success Criteria**:
- ✅ Task detected as coding (no manual mode switch)
- ✅ Delegation status visible
- ✅ Results synthesized clearly
- ✅ Total time <20s
- ✅ Files listed in response

### Scenario 3: Multi-File Modification

**Objective**: Test complex task spanning multiple files

**Test Case**:
```
User: "Add email verification to the user registration system"

Expected Changes:
1. Modify app/routers/auth.py (add verification endpoint)
2. Modify app/services/email_service.py (send verification email)
3. Create app/models/verification.py (verification token model)
4. Update tests/test_auth.py (add verification tests)

Validation:
- All 4 files modified/created
- Changes are cohesive
- Security best practices followed
- Tests comprehensive
```

**Success Criteria**:
- ✅ 3-4 files modified correctly
- ✅ Code changes integrate properly
- ✅ No breaking changes
- ✅ Reasoning shows planning

### Scenario 4: Bug Fix with Context

**Objective**: Test debugging with codebase context

**Setup**:
```
Existing buggy code in app/services/user_service.py
```

**Test Case**:
```
User: "Fix the bug in user_service.py where duplicate emails are allowed"

Expected Flow:
1. Read existing user_service.py
2. Identify bug (missing unique constraint check)
3. Propose fix
4. Write corrected code
5. Generate test to prevent regression

Validation:
- Bug correctly identified
- Fix is minimal (surgical change)
- Test added for regression prevention
- Explanation of bug provided
```

**Success Criteria**:
- ✅ Bug identified in reasoning
- ✅ Minimal code change
- ✅ Test prevents regression
- ✅ Explanation clear

### Scenario 5: Test Generation Only

**Objective**: Test generating tests for existing code

**Test Case**:
```
User: "Write comprehensive tests for app/services/auth_service.py"

Expected:
1. Read auth_service.py
2. Analyze functions and edge cases
3. Generate test file with:
   - Unit tests for each function
   - Edge case coverage
   - Mock external dependencies
   - Assertion coverage

Validation:
- All functions tested
- Edge cases covered
- Mocks used appropriately
- Tests pass
```

**Success Criteria**:
- ✅ >90% code coverage
- ✅ All functions tested
- ✅ Edge cases included
- ✅ Tests pass on first run

### Scenario 6: Reasoning Preservation Across Tool Calls

**Objective**: Validate reasoning blocks preserved during tool use

**Test Case**:
```
User: "Refactor the database connection code to use connection pooling"

Expected:
1. Reasoning: "First, I need to read the current implementation"
2. Tool: read_file(app/database.py)
3. Reasoning: "The current code uses direct connections. I'll add pooling..."
4. Tool: write_file(app/database.py, [refactored code])
5. Reasoning: "Now I need to update the tests..."
6. Tool: write_file(tests/test_database.py, [updated tests])

Validation:
- Reasoning blocks present at each step
- reasoning_details preserved in conversation history
- Thinking process visible to user
- No reasoning gaps
```

**Success Criteria**:
- ✅ Reasoning visible before each tool call
- ✅ reasoning_details in API responses
- ✅ Conversation history maintains sequence
- ✅ No corrupted reasoning blocks

### Scenario 7: RAG Practice Effectiveness

**Objective**: Validate RAG improves code quality

**Test Case**:
```
Setup: Ingest practice about "Error Handling in FastAPI"

User: "Create an endpoint that might fail"

Expected:
1. RAG retrieves error handling practice
2. Generated code includes:
   - Try-catch blocks
   - HTTPException usage
   - Proper status codes
   - Error response models

Validation:
- Practice appears in system prompt
- Practice patterns visible in generated code
- Error handling comprehensive
```

**Success Criteria**:
- ✅ RAG retrieves relevant practice (>0.8 similarity)
- ✅ Code follows practice guidance
- ✅ Practice usage tracked
- ✅ Success rate updated

### Scenario 8: Max Iterations Handling

**Objective**: Test graceful handling when task exceeds iteration limit

**Test Case**:
```
User: "Build a complete e-commerce platform with 20 features"

Expected:
1. Agent starts implementing
2. Uses 15-18 iterations
3. Reaches max_iterations limit
4. Returns partial completion status
5. Lists what was completed
6. Suggests continuing in new task

Validation:
- Partial work saved correctly
- Status = "partial"
- Clear summary of progress
- No data loss
```

**Success Criteria**:
- ✅ Stops at max_iterations (20)
- ✅ Partial results returned
- ✅ Files created are valid
- ✅ User can continue work

### Scenario 9: Language/Framework Detection

**Objective**: Test automatic language/framework inference

**Test Case**:
```
No explicit language specified:

User: "Create a login form"

Expected:
1. Infer: TypeScript + React (frontend context)
2. RAG retrieves React patterns
3. Generated code uses TypeScript types

User: "Create an API endpoint for login"

Expected:
1. Infer: Python + FastAPI (backend context)
2. RAG retrieves FastAPI patterns
3. Generated code uses Pydantic
```

**Success Criteria**:
- ✅ Correct language inferred
- ✅ Correct framework patterns used
- ✅ RAG retrieval accurate

### Scenario 10: User Memory Integration

**Objective**: Test coding preferences from memory system

**Setup**:
```
User memory includes:
- "Prefers dark mode UI designs"
- "Uses Zustand for state management"
- "Writes tests first (TDD)"
```

**Test Case**:
```
User: "Create a settings page"

Expected:
1. Memory retrieved before RAG
2. Dark mode colors used in component
3. Zustand pattern used if state needed
4. Tests written before implementation

Validation:
- Memory context in system prompt
- Preferences applied automatically
- No explicit instruction needed
```

**Success Criteria**:
- ✅ User preferences applied
- ✅ Memory context visible in reasoning
- ✅ Consistent with past sessions

---

## Performance Benchmarks

### Latency Targets

| Scenario | Target | Measured | Status |
|----------|--------|----------|--------|
| Simple component (200 LOC) | <15s | ___s | ⏳ |
| API endpoint (100 LOC) | <10s | ___s | ⏳ |
| Multi-file task (500 LOC) | <30s | ___s | ⏳ |
| Test generation (200 LOC) | <15s | ___s | ⏳ |
| Bug fix (20 LOC change) | <8s | ___s | ⏳ |

### Quality Metrics

| Metric | Target | Measured | Status |
|--------|--------|----------|--------|
| Code linting pass rate | >95% | ___% | ⏳ |
| Test pass rate (generated tests) | >90% | ___% | ⏳ |
| RAG retrieval accuracy | >80% | ___% | ⏳ |
| Reasoning block preservation | 100% | ___% | ⏳ |
| Coordinator delegation accuracy | >90% | ___% | ⏳ |

### Token Efficiency

| Scenario | Input Tokens | Output Tokens | Cost |
|----------|--------------|---------------|------|
| Simple component | ___K | ___K | $____ |
| API endpoint | ___K | ___K | $____ |
| Multi-file task | ___K | ___K | $____ |

**Target**: <$0.10 per task average

---

## Test Implementation

### Automated Test Suite

**File**: `tests/e2e/test_coding_subagent.py`

```python
import pytest
import asyncio
from typing import Dict, Any

@pytest.mark.e2e
class TestCodingSubagentE2E:
    """End-to-end tests for coding subagent system"""
    
    @pytest.mark.asyncio
    async def test_direct_mode_simple_component(self, client, db):
        """Scenario 1: Direct coding mode"""
        
        response = await client.post("/api/coding-chat", json={
            "message": "Create a React button component with hover effects",
            "user_id": "test-user"
        })
        
        # Collect SSE events
        events = []
        async for line in response.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
        
        # Validate event sequence
        assert any(e['type'] == 'reasoning' for e in events)
        assert any(e['type'] == 'content' for e in events)
        assert any(e['type'] == 'done' for e in events)
        
        # Validate reasoning blocks
        reasoning_events = [e for e in events if e['type'] == 'reasoning']
        assert len(reasoning_events) >= 2
        
        # Validate file creation
        done_event = next(e for e in events if e['type'] == 'done')
        assert 'conversation_id' in done_event
    
    @pytest.mark.asyncio
    async def test_coordinator_delegation(self, client, db):
        """Scenario 2: Automatic delegation"""
        
        response = await client.post("/api/chat", json={
            "message": "Create a FastAPI endpoint to get user profile by ID",
            "user_id": "test-user"
        })
        
        events = []
        async for line in response.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
        
        # Verify delegation
        assert any(
            e.get('status') == 'delegating' 
            for e in events if e.get('type') == 'status'
        )
        
        # Verify tool call
        assert any(
            e.get('tool_name') == 'execute_coding_task'
            for e in events if e.get('type') == 'tool_call'
        )
    
    @pytest.mark.asyncio
    async def test_reasoning_preservation(self, client, db):
        """Scenario 6: Reasoning across tool calls"""
        
        # Start coding task
        response = await client.post("/api/coding-chat", json={
            "message": "Refactor database connection to use pooling",
            "user_id": "test-user"
        })
        
        events = []
        reasoning_blocks = []
        tool_calls = []
        
        async for line in response.iter_lines():
            if line.startswith("data: "):
                event = json.loads(line[6:])
                events.append(event)
                
                if event['type'] == 'reasoning':
                    reasoning_blocks.append(event)
                elif event['type'] == 'tool_call':
                    tool_calls.append(event)
        
        # Validate reasoning before each tool call
        assert len(reasoning_blocks) >= len(tool_calls)
        
        # Get conversation history
        conv_id = next(e['conversation_id'] for e in events if e['type'] == 'done')
        messages = await get_conversation_messages(db, conv_id)
        
        # Validate reasoning_details preserved
        assistant_messages = [m for m in messages if m['role'] == 'assistant']
        for msg in assistant_messages:
            if msg.get('metadata', {}).get('reasoning_blocks'):
                assert len(msg['metadata']['reasoning_blocks']) > 0
    
    @pytest.mark.asyncio
    async def test_rag_effectiveness(self, client, db):
        """Scenario 7: RAG improves code quality"""
        
        # Insert test practice
        await insert_practice(db, {
            'title': 'FastAPI Error Handling',
            'category': 'error_handling',
            'content': 'Always use HTTPException with proper status codes...',
            'language': 'python',
            'framework': 'fastapi'
        })
        
        # Generate code
        response = await client.post("/api/coding-chat", json={
            "message": "Create an endpoint that fetches user data",
            "user_id": "test-user"
        })
        
        # Extract generated code
        content = ""
        async for line in response.iter_lines():
            if line.startswith("data: "):
                event = json.loads(line[6:])
                if event['type'] == 'content':
                    content += event['content']
        
        # Validate error handling present
        assert 'HTTPException' in content
        assert 'try:' in content or 'except' in content
        
        # Validate practice was used
        practice_id = await get_practice_id(db, 'FastAPI Error Handling')
        usage = await get_practice_usage(db, practice_id)
        assert usage['usage_count'] > 0
```

### Manual Test Checklist

**Before Each Test Session**:
- [ ] Database migrations up to date
- [ ] RAG corpus ingested (20+ practices)
- [ ] Both servers running (backend + frontend)
- [ ] Desktop Commander MCP active
- [ ] Clear test data prepared

**UI Tests** (Manual):
- [ ] Mode toggle switches correctly
- [ ] Reasoning blocks expand/collapse
- [ ] Code blocks have syntax highlighting
- [ ] Copy button works on code
- [ ] Status updates appear in real-time
- [ ] Error messages displayed properly
- [ ] Conversation list shows coding chats separately

**Performance Tests**:
- [ ] Measure all latency targets
- [ ] Monitor token usage
- [ ] Check memory consumption
- [ ] Validate concurrent requests (10+)

---

## Load Testing

### Concurrent Coding Tasks

```python
# File: tests/load/test_concurrent_coding.py

@pytest.mark.load
async def test_concurrent_coding_tasks():
    """Test 10 concurrent coding tasks"""
    
    tasks = [
        "Create a React button component",
        "Create a FastAPI user endpoint",
        "Write tests for auth service",
        # ... 10 total
    ]
    
    async def execute_task(task: str):
        start = time.time()
        response = await client.post("/api/coding-chat", json={
            "message": task,
            "user_id": f"test-user-{hash(task)}"
        })
        duration = time.time() - start
        return duration, response.status
    
    results = await asyncio.gather(*[execute_task(t) for t in tasks])
    
    # Validate
    durations = [r[0] for r in results]
    assert all(r[1] == 200 for r in results)
    assert max(durations) < 60  # All complete in <60s
    assert sum(durations) / len(durations) < 20  # Avg <20s
```

---

## Success Criteria

### Functional Requirements

✅ **Direct Coding Mode**:
- All 10 scenarios pass
- Reasoning blocks visible
- Tool calls execute correctly
- Files created successfully

✅ **Coordinator Delegation**:
- Coding tasks detected (>90%)
- Delegation transparent to user
- Results synthesized clearly
- Non-coding tasks stay with Grok

✅ **RAG System**:
- Practices retrieved correctly
- Code quality improved
- Usage metrics tracked
- Deduplication working

✅ **Reasoning Preservation**:
- Blocks preserved across tool calls
- Conversation history maintains sequence
- No corrupted reasoning
- Visible in UI

### Performance Requirements

✅ **Latency**:
- Simple tasks: <15s
- Complex tasks: <30s
- Bug fixes: <10s
- RAG retrieval: <100ms

✅ **Quality**:
- Code linting: >95% pass rate
- Tests generated: >90% pass rate
- RAG accuracy: >80%
- No regressions in existing features

✅ **Reliability**:
- No crashes under load
- Graceful error handling
- Max iterations respected
- Partial results recoverable

---

## Bug Tracking Template

```markdown
## Bug Report: [Title]

**Date**: YYYY-MM-DD
**Severity**: Critical | High | Medium | Low
**Scenario**: [Which test scenario]

**Steps to Reproduce**:
1. ...
2. ...
3. ...

**Expected**:
...

**Actual**:
...

**Logs**:
```
[paste relevant logs]
```

**Impact**:
...

**Proposed Fix**:
...
```

---

## Rollback Criteria

Rollback entire feature if:
- ❌ >20% of test scenarios fail
- ❌ Critical bugs in reasoning preservation
- ❌ Performance >2x targets
- ❌ Data corruption in RAG system
- ❌ Breaking changes in main chat

---

## Sign-Off Checklist

Before marking as complete:

**Testing**:
- [ ] All 10 scenarios pass
- [ ] Performance benchmarks met
- [ ] Load testing successful
- [ ] Manual UI testing complete
- [ ] Edge cases covered

**Documentation**:
- [ ] Test results documented
- [ ] Known issues listed
- [ ] Usage guide updated
- [ ] API docs updated

**Production Readiness**:
- [ ] Monitoring in place
- [ ] Error tracking configured
- [ ] Rollback plan tested
- [ ] Team trained on features

**Sign-Off**:
- [ ] Developer: _____________ Date: _______
- [ ] QA: _____________ Date: _______
- [ ] Product: _____________ Date: _______

---

## Next Steps After Validation

1. **Beta Release**: Enable for limited users
2. **Monitoring**: Watch metrics closely
3. **Iteration**: Fix bugs, improve quality
4. **Scale**: Increase user access gradually
5. **Features**: Add advanced capabilities (canvas mode, batch operations, etc.)