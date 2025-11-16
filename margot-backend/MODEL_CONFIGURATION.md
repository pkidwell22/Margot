# LLM Model Configuration

## Current Configuration

Margot uses **Qwen3-235B-A22B-Instruct-2507** as the coordinator model for:
- Tool calling and orchestration
- Multi-step reasoning (ReAct loop)
- Response generation

### Model Details

- **Model ID**: `qwen/qwen3-235b-a22b-2507`
- **Provider**: OpenRouter
- **Context Length**: 262,144 tokens
- **Pricing**: $0.08 input / $0.55 output per million tokens
- **Capabilities**:
  - ✅ Function/tool calling with OpenAI-compatible schema
  - ✅ Structured outputs (JSON)
  - ✅ Streaming support
  - ✅ Strong performance on reasoning, math, and code generation

## Configuration Files

The model is configured in two places:

1. **Environment Variable** (`.env` file):
   ```bash
   COORDINATOR_MODEL=qwen/qwen3-235b-a22b-2507
   ```

2. **Fallback Default** (`app/config.py` line 32):
   ```python
   coordinator_model: str = "qwen/qwen3-235b-a22b-2507"
   ```

## Switching Models

To test different models, update the `COORDINATOR_MODEL` in `.env`:

```bash
# Use Qwen (current)
COORDINATOR_MODEL=qwen/qwen3-235b-a22b-2507

# Switch to Claude 3.5 Sonnet (best tool calling accuracy)
COORDINATOR_MODEL=anthropic/claude-3-5-sonnet-20241022

# Switch to GPT-4o (strong general performance)
COORDINATOR_MODEL=openai/gpt-4o

# Switch back to previous default
COORDINATOR_MODEL=openrouter/deepseek/deepseek-r1-distill-qwen-32b
```

After changing the model, restart the backend:
```bash
pkill -f "uvicorn app.main:app"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Testing the Model

### Quick Verification Test

Run the included test script:
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
./venv/bin/python test_qwen_model.py
```

This tests:
1. ✅ Model configuration is loaded correctly
2. ✅ Basic completion works
3. ✅ Tool calling with JSON arguments works

### Critical Test Scenarios

Test these scenarios via the Margot UI or API to verify tool calling reliability:

#### Test 1: GA4 Analytics Query
```
Query: "What was Gate Depot's revenue from October 25 to November 13, 2025?"
Expected: Should call gcloud_run_ga4_report with correct parameters
Success: Returns actual data, not hallucinated numbers
```

#### Test 2: Web Search Query
```
Query: "Who won the 2024 World Series?"
Expected: Should call search_web (returns 10 results by default)
Success: Returns real search results with comprehensive coverage, not training data
```

#### Test 3: File Operations
```
Query: "What's in /Users/patrickkidwell/Desktop/Margot/documents/moby-dick.txt?"
Expected: Should call read_file with correct path
Success: Returns actual file contents
```

#### Test 4: GitHub Repository Query
```
Query: "Tell me about this github repo: https://github.com/bonejohnson8/BONERBOTS-OPEN-SOURCE-PUBLIC-v1.0.git"
Expected: Should call github_search_repositories and github_get_file_contents
Success: Valid JSON arguments, no parsing errors, completes in 2-3 iterations
```

#### Test 5: Multi-step Analytics Query
```
Query: "What's the total transactions for Gate Depot from October 1-15 AND October 16-31 combined?"
Expected: Should make exactly 2 calls to gcloud_run_ga4_report (one per date range)
Success: Makes 2 calls, not 0 (hallucination) or 19 (tool spam)
```

#### Test 6: Complex Reasoning Without Tools
```
Query: "Explain the difference between REST and GraphQL APIs"
Expected: Should NOT call any tools, just respond from knowledge
Success: Quality response without unnecessary tool calls
```

## Success Metrics

### Tool Calling Accuracy
- ✅ 100% tool call rate for queries requiring external data (Tests 1-5)
- ✅ 0% false positive tool calls for knowledge queries (Test 6)

### JSON Quality
- ✅ 0 JSON parsing errors across all test queries
- ✅ Valid tool arguments on first attempt

### Performance
- ✅ 2-4 iterations max for multi-step queries
- ✅ <10s response time for typical queries
- ✅ <500ms TTFT (time to first token)

## Rollback Plan

If the Qwen model exhibits:
- ❌ >33% tool skipping rate (misses 2+ out of 6 tests)
- ❌ >10% JSON parsing errors
- ❌ Tool spam (>5 unnecessary tool calls in Test 5)

**Immediate rollback** (no code restart needed):
```bash
# Edit .env
COORDINATOR_MODEL=anthropic/claude-3-5-sonnet-20241022

# Restart backend
pkill -f "uvicorn app.main:app"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Initial Test Results

**Date**: 2025-11-15
**Test**: Basic tool calling verification
**Result**: ✅ PASSED

```
✓ Model Configuration: qwen/qwen3-235b-a22b-2507
✓ Basic Completion: Working
✓ Tool Calling: Working (made appropriate tool call with valid JSON)
  - Function: get_weather
  - Arguments: {"location": "San Francisco", "unit": "celsius"}
```

The model successfully:
- Made a tool call instead of hallucinating an answer
- Generated valid JSON arguments
- Used correct function name

## Architecture Notes

- The model is used via OpenRouter's OpenAI-compatible API
- LLM service is in `app/services/llm_service.py`
- Tool calling uses `tool_choice="auto"` - the model decides when to call tools
- Error handling includes JSON parsing retry logic (defense-in-depth)
- ReAct loop architecture remains unchanged

## Cost Monitoring

Track token usage and costs:
- Qwen: $0.08 input / $0.55 output per million tokens
- Claude 3.5 Sonnet: $3.00 input / $15.00 output per million tokens
- GPT-4o: $2.50 input / $10.00 output per million tokens

Qwen is significantly cheaper than Claude/GPT-4o, making it cost-effective for high-volume usage if tool calling quality is comparable.
