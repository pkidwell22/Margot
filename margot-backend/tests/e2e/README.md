# End-to-End Tests for Freya Coding Subagent

Comprehensive E2E testing suite validating the entire coding subagent system from RAG retrieval to UI display.

## Test Scenarios Covered

| Scenario | Test Class | Description |
|----------|------------|-------------|
| 1 | `TestDirectCodingMode` | Direct chat with coding subagent via UI |
| 2 | `TestCoordinatorDelegation` | Automatic delegation from Grok coordinator |
| 6 | `TestReasoningPreservation` | Reasoning blocks preserved across tool calls |
| 7 | `TestRAGEffectiveness` | RAG improves code quality |
| Performance | `TestPerformanceBenchmarks` | Latency and quality metrics |

## Prerequisites

1. **Database**: Test database with migrations applied
2. **RAG Corpus**: At least 2 test practices ingested
3. **MCP Servers**: Desktop Commander running
4. **Environment**: Test environment variables configured

## Running Tests

### All E2E Tests
```bash
pytest tests/e2e/ -v -m e2e
```

### Single Test
```bash
pytest tests/e2e/test_coding_subagent.py::TestDirectCodingMode::test_simple_component_creation -v
```

### With Coverage
```bash
pytest tests/e2e/ -v -m e2e --cov=app --cov-report=html
```

### Performance Tests Only
```bash
pytest tests/e2e/test_coding_subagent.py::TestPerformanceBenchmarks -v
```

## Test Structure

```
tests/e2e/
├── README.md                       # This file
├── test_coding_subagent.py         # Main E2E test suite
├── conftest.py                     # Shared fixtures
└── test_load.py                    # Load/stress tests
```

## Expected Behavior

### Scenario 1: Direct Coding Mode
- **Input**: "Create a React button component with hover effects"
- **Expected**:
  - 2+ reasoning blocks
  - Component code generated
  - Response in <15s
  - Conversation created

### Scenario 2: Coordinator Delegation
- **Input**: "Create a FastAPI endpoint to get user profile by ID"
- **Expected**:
  - Delegation status event
  - `execute_coding_task` tool called
  - Files listed in response
  - Response in <20s

### Scenario 6: Reasoning Preservation
- **Input**: "Read database file and add connection pool"
- **Expected**:
  - Reasoning blocks before each tool call
  - Tool calls execute in sequence
  - Reasoning preserved in conversation history

### Scenario 7: RAG Effectiveness
- **Input**: "Create a FastAPI endpoint that fetches user data"
- **Expected**:
  - Error handling practice retrieved
  - Generated code includes HTTPException
  - Practice usage tracked

## Performance Targets

| Metric | Target | Test |
|--------|--------|------|
| Simple component (200 LOC) | <15s | `test_simple_task_latency` |
| API endpoint (100 LOC) | <10s | `test_coordinator_delegation` |
| RAG retrieval | <100ms | Measured in RAG tests |
| Code linting pass rate | >95% | Manual validation |
| Test pass rate | >90% | Manual validation |

## Debugging Failed Tests

### Check Logs
```bash
# Backend logs
tail -f logs/app.log

# MCP logs
tail -f logs/mcp_desktop_commander.log
```

### Inspect Database
```bash
psql $DATABASE_URL -c "SELECT * FROM coding_practices LIMIT 5;"
psql $DATABASE_URL -c "SELECT * FROM messages ORDER BY created_at DESC LIMIT 10;"
```

### Manual Test
```bash
# Test RAG retrieval
python scripts/validate_practices.py --verbose

# Test MCP connection
python -c "from app.mcp.desktop_commander import get_desktop_commander_client; import asyncio; asyncio.run(get_desktop_commander_client().list_tools())"
```

## Common Issues

### 1. No Reasoning Blocks
- **Cause**: MiniMax-M2 not returning reasoning_details
- **Fix**: Check model configuration, ensure reasoning is enabled

### 2. Delegation Not Working
- **Cause**: Coordinator prompt not detecting coding tasks
- **Fix**: Check `prompts/coordinator.txt` has coding delegation section

### 3. RAG Not Retrieving
- **Cause**: Practices not ingested or embeddings missing
- **Fix**: Run `python scripts/ingest_practices.py`

### 4. Timeout Errors
- **Cause**: MCP server not responding or slow network
- **Fix**: Check MCP server status, increase timeout

## Test Data Cleanup

After tests:
```sql
-- Clean test conversations
DELETE FROM conversations WHERE user_id LIKE 'test-user-%';

-- Clean test practices
DELETE FROM coding_practices WHERE metadata->>'source' = 'test';
```

## CI/CD Integration

```yaml
# .github/workflows/e2e-tests.yml
name: E2E Tests

on: [push, pull_request]

jobs:
  e2e:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - name: Setup Python
        uses: actions/setup-python@v2
      - name: Install dependencies
        run: pip install -r requirements.txt
      - name: Run migrations
        run: alembic upgrade head
      - name: Ingest practices
        run: python scripts/ingest_practices.py
      - name: Run E2E tests
        run: pytest tests/e2e/ -v -m e2e --maxfail=1
```

## Next Steps

After E2E tests pass:
1. **Load Testing**: Test concurrent requests (`tests/load/`)
2. **Manual UI Testing**: Validate frontend behavior
3. **Performance Profiling**: Identify bottlenecks
4. **Production Validation**: Test in staging environment
