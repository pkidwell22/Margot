# Ticket: Debug and Optimize Slow Response Times (10-15s First Token)

## Problem
Simple chat queries taking 10-15 seconds for first response. This is **unacceptably slow** - should be under 1-2 seconds for first token.

**Expected Performance**:
- Time to First Token (TTFT): < 1 second
- Simple query response: 1-2 seconds total
- Complex query response: 3-5 seconds total

**Current Performance**:
- First response: 10-15 seconds ❌

This suggests a **blocking operation** or **misconfiguration** somewhere in the chain, not normal LLM latency.

---

## Investigation Strategy

We need to find where the 10-15 seconds is being spent. It's likely one of:
1. **Tool loading delay** (85+ tools being loaded on every request)
2. **Synchronous MCP initialization** (blocking the request)
3. **Network timeout/retry** (waiting for failed connection)
4. **LLM provider issue** (OpenRouter routing delay, model cold start)
5. **ReAct loop overhead** (unnecessary tool preparation)

---

## Step 1: Add Detailed Timing Instrumentation

### Backend - Add Timing Logs

**File**: `backend/routes/chat.py` (or wherever chat endpoint is)

**Add timing at every step**:

```python
import time
from datetime import datetime

@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    start_time = time.time()
    
    def log_timing(step: str):
        elapsed = time.time() - start_time
        logger.info(f"⏱️  [{elapsed:.3f}s] {step}")
    
    log_timing("Request received")
    
    # Before tool loading
    log_timing("Starting tool preparation")
    
    # Load tools (THIS IS LIKELY THE BOTTLENECK)
    available_tools = await get_available_tools()
    log_timing(f"Tools loaded ({len(available_tools)} tools)")
    
    # Before LLM call
    log_timing("Starting LLM request to OpenRouter")
    
    # Make OpenRouter call
    response = await openrouter_client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=messages,
        tools=available_tools,
        stream=True
    )
    log_timing("LLM stream started")
    
    # First chunk
    first_chunk = True
    async for chunk in response:
        if first_chunk:
            log_timing("🎯 FIRST TOKEN RECEIVED")
            first_chunk = False
        
        # Stream to client
        yield chunk
    
    log_timing("Stream completed")
```

**Purpose**: This will show EXACTLY where the 10-15 seconds is spent.

---

## Step 2: Optimize Tool Loading (Most Likely Culprit)

### Issue: Loading 85 Tools on Every Request

**Current behavior** (suspected):
```python
# BAD - Loads all 85 tools synchronously on every request
async def chat_stream(request: ChatRequest):
    tools = []
    
    # Desktop Commander - 25 tools
    tools.extend(await desktop_commander_mcp.list_tools())
    
    # GitHub MCP - 26 tools
    tools.extend(await github_mcp.list_tools())
    
    # Google Cloud MCP - 30+ tools
    tools.extend(await google_cloud_mcp.list_tools())
    
    # Firecrawl, etc.
    tools.extend(await firecrawl_mcp.list_tools())
    
    # This could take 5-10 seconds if each MCP is slow!
```

### Solution: Cache Tool Schemas at Startup

**File**: `backend/main.py` (or app initialization)

**Load tools ONCE at startup**:

```python
from fastapi import FastAPI
from contextlib import asynccontextmanager

# Global cache
_tool_schemas_cache = None

async def initialize_tool_schemas():
    """Load all tool schemas once at startup"""
    global _tool_schemas_cache
    
    if _tool_schemas_cache is not None:
        return _tool_schemas_cache
    
    logger.info("🔧 Initializing tool schemas (one-time startup cost)...")
    start = time.time()
    
    tools = []
    
    # Load from each MCP server
    tools.extend(await desktop_commander_mcp.list_tools())
    tools.extend(await github_mcp.list_tools())
    tools.extend(await google_cloud_mcp.list_tools())
    tools.extend(await firecrawl_mcp.list_tools())
    
    _tool_schemas_cache = tools
    
    elapsed = time.time() - start
    logger.info(f"✅ Loaded {len(tools)} tools in {elapsed:.2f}s")
    
    return tools

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("🚀 Starting FastAPI application...")
    
    # Initialize tool schemas once
    await initialize_tool_schemas()
    
    yield
    
    # Shutdown
    logger.info("👋 Shutting down...")

app = FastAPI(lifespan=lifespan)
```

**In chat endpoint**:

```python
@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    # Use cached tools (instant)
    tools = _tool_schemas_cache
    
    # Now make LLM call immediately
    response = await openrouter_client.chat.completions.create(...)
```

**Expected improvement**: Eliminate 5-10s of tool loading per request.

---

## Step 3: Optimize OpenRouter Configuration

### Check for Unnecessary Retries/Timeouts

**File**: Where OpenRouter client is configured

**Current config** (suspected):
```python
client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
    timeout=60.0,  # Too long?
    max_retries=3  # Retry logic adding delay?
)
```

**Optimized config**:
```python
client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
    timeout=10.0,  # Fail fast
    max_retries=0  # No retries on first request (fail immediately)
)
```

**Also check OpenRouter headers** - ensure you're not triggering model routing delays:

```python
extra_headers = {
    "HTTP-Referer": "https://margot.ai",
    "X-Title": "Margot",
}
```

---

## Step 4: Check for Synchronous Blocking Operations

### Find Any Blocking Calls

**Search for blocking I/O**:
```bash
cd backend
grep -r "requests\." . | grep -v "async"  # Non-async HTTP calls
grep -r "time\.sleep" .                    # Blocking sleeps
grep -r "\.get()" . | grep -v "async"      # Synchronous dict access
grep -r "open(" . | grep -v "async"        # Blocking file I/O
```

**Common culprits**:
```python
# BAD - Blocks event loop
import requests
response = requests.get("https://api.example.com")

# GOOD - Async
import httpx
async with httpx.AsyncClient() as client:
    response = await client.get("https://api.example.com")
```

**Fix any blocking operations** by making them async or running in executor:
```python
import asyncio
from concurrent.futures import ThreadPoolExecutor

executor = ThreadPoolExecutor(max_workers=4)

# If you MUST use blocking code
result = await asyncio.get_event_loop().run_in_executor(
    executor,
    blocking_function,
    args
)
```

---

## Step 5: Profile the ReAct Loop

### Check If ReAct Loop Is Running When Not Needed

**File**: ReAct loop implementation

**Issue**: If the ReAct loop is checking for tools on EVERY request (even simple ones), it's wasting time.

**Current** (suspected):
```python
# BAD - Always runs ReAct preparation
async def chat_stream(request: ChatRequest):
    # Prepare for tool calling every time
    available_tools = await get_all_tools()  # Slow!
    
    # Even if query is simple "Hey Margot"
    response = await llm.chat(tools=available_tools)
```

**Optimized**:
```python
# GOOD - Only prepare tools if needed
async def chat_stream(request: ChatRequest):
    # Quick check: does query need tools?
    needs_tools = requires_tools(request.message)
    
    if needs_tools:
        tools = _tool_schemas_cache  # Fast cached lookup
    else:
        tools = None  # No tool overhead for simple queries
    
    response = await llm.chat(tools=tools)
```

**Simple heuristic** for when tools are needed:
```python
def requires_tools(message: str) -> bool:
    """Quick check if message likely needs tools"""
    message_lower = message.lower()
    
    # Temporal indicators
    temporal = ['current', 'latest', 'recent', 'today', 'now', 'this week']
    if any(word in message_lower for word in temporal):
        return True
    
    # Action words
    actions = ['search', 'find', 'look up', 'analyze', 'calculate']
    if any(word in message_lower for word in actions):
        return True
    
    # Short greetings don't need tools
    if len(message.split()) <= 3 and any(greeting in message_lower for greeting in ['hi', 'hello', 'hey']):
        return False
    
    # Default: provide tools (conservative)
    return True
```

---

## Step 6: Check OpenRouter Model Availability

### Verify gpt-oss-120b Isn't Cold Starting

**Test OpenRouter latency directly**:

```bash
# Time a simple OpenRouter request
time curl https://openrouter.ai/api/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $OPENROUTER_API_KEY" \
  -d '{
    "model": "openai/gpt-oss-120b",
    "messages": [{"role": "user", "content": "Hi"}],
    "stream": true
  }' \
  --no-buffer
```

**Expected**: First chunk should arrive in < 2 seconds.

**If slow (>5s)**, the issue is OpenRouter/model availability:
- gpt-oss-120b might have cold start delays
- Try alternative models: `openai/gpt-4o-mini` or `anthropic/claude-3.5-sonnet`
- Check OpenRouter status page

---

## Step 7: Add Performance Monitoring

### Track Metrics Over Time

**Add to chat endpoint**:

```python
from prometheus_client import Histogram

# Define metrics
chat_latency = Histogram(
    'chat_latency_seconds',
    'Chat request latency',
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 15.0]
)

ttft = Histogram(
    'time_to_first_token_seconds',
    'Time to first token',
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0]
)

@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    start = time.time()
    first_token_time = None
    
    async for chunk in response:
        if first_token_time is None:
            first_token_time = time.time() - start
            ttft.observe(first_token_time)
            logger.info(f"⚡ TTFT: {first_token_time:.3f}s")
        
        yield chunk
    
    total_time = time.time() - start
    chat_latency.observe(total_time)
    logger.info(f"⏱️  Total: {total_time:.3f}s")
```

---

## Step 8: Frontend - Check for Delays

### Verify Frontend Isn't Adding Latency

**Add timing in frontend**:

```typescript
const sendMessage = async (message: string) => {
  const startTime = performance.now();
  console.log('[PERF] Message sent:', startTime);
  
  const eventSource = new EventSource(`${API_URL}/chat/stream`);
  
  eventSource.onopen = () => {
    const connectionTime = performance.now() - startTime;
    console.log(`[PERF] Connection opened: ${connectionTime}ms`);
  };
  
  let firstTokenReceived = false;
  eventSource.onmessage = (event) => {
    if (!firstTokenReceived) {
      const ttft = performance.now() - startTime;
      console.log(`[PERF] 🎯 First token: ${ttft}ms`);
      firstTokenReceived = true;
    }
  };
};
```

**Check browser Network tab**:
- Time to connect
- Time to first byte (TTFB)
- Should be < 100ms for connection, < 2s for first data

---

## Quick Win Checklist

Try these in order for immediate improvements:

### 1. Cache Tool Schemas (Expected: -5 to -10s)
```python
# Load tools once at startup, not per request
_tool_schemas_cache = await load_all_tools()
```

### 2. Remove Tool Overhead for Simple Queries (Expected: -2 to -5s)
```python
# Don't send 85 tools for "Hey Margot"
if is_simple_greeting(message):
    tools = None
```

### 3. Reduce OpenRouter Timeout (Expected: -0 to -2s)
```python
# Fail fast instead of waiting
timeout=10.0, max_retries=0
```

### 4. Remove Any Blocking Operations (Expected: Variable)
```python
# Replace synchronous calls with async
await asyncio.gather(...)
```

### 5. Check Model Availability (Expected: Variable)
```bash
# Test if model is slow/cold starting
curl OpenRouter directly
```

---

## Diagnostic Commands

Run these to gather performance data:

```bash
# 1. Check backend logs for timing
# (Add timing logs from Step 1 first)
tail -f backend.log | grep "⏱️"

# 2. Test OpenRouter directly
time curl https://openrouter.ai/api/v1/chat/completions \
  -H "Authorization: Bearer $OPENROUTER_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"openai/gpt-oss-120b","messages":[{"role":"user","content":"Hi"}]}' \
  --no-buffer

# 3. Profile Python code
python -m cProfile -o profile.stats backend/main.py
python -m pstats profile.stats
# Then: sort cumtime, stats 20

# 4. Check for blocking operations
cd backend
grep -r "time\.sleep\|requests\.\|open(" . | grep -v ".pyc"
```

---

## Expected Results After Optimization

| Metric | Before | After | Target |
|--------|--------|-------|--------|
| Tool loading | 5-10s | <0.001s | Cached |
| TTFT (simple) | 10-15s | <1s | <500ms |
| TTFT (complex) | 10-15s | 1-2s | <2s |
| Total (simple) | 15-20s | 1-2s | <2s |
| Total (complex) | 20-30s | 3-5s | <5s |

---

## Most Likely Root Causes (Ranked)

1. **Tool schemas loaded per-request** (80% likely) → Cache at startup
2. **Synchronous MCP initialization** (60% likely) → Make async or cached
3. **Unnecessary tool preparation** (40% likely) → Skip for simple queries
4. **OpenRouter model cold start** (30% likely) → Test directly
5. **Blocking I/O operations** (20% likely) → Convert to async

---

## Implementation Priority

**Phase 1: Immediate Wins** (Do first)
- [ ] Add timing instrumentation (Step 1)
- [ ] Cache tool schemas at startup (Step 2)
- [ ] Run diagnostics to identify bottleneck

**Phase 2: Quick Optimizations** (After identifying bottleneck)
- [ ] Optimize OpenRouter config (Step 3)
- [ ] Remove blocking operations (Step 4)
- [ ] Add simple query detection (Step 5)

**Phase 3: Monitoring** (Ongoing)
- [ ] Add performance metrics (Step 7)
- [ ] Add frontend timing (Step 8)
- [ ] Track improvements over time

---

## Success Criteria

After optimization:

1. ✅ Simple queries ("Hey Margot") respond in < 2 seconds
2. ✅ Complex queries respond in < 5 seconds
3. ✅ Time to first token < 1 second for 95% of requests
4. ✅ No blocking operations in critical path
5. ✅ Tool schemas cached and reused across requests
6. ✅ Performance metrics tracked and logged

---

## Notes

**Critical Path**:
```
User sends message
  ↓
Backend receives request (should be <100ms)
  ↓
Load tools (BOTTLENECK - currently 5-10s, should be <0.001s)
  ↓
Call OpenRouter (should be <1s to first token)
  ↓
Stream response to user
```

**Key Insight**: If tool loading takes 5-10s per request, that alone explains the slow response time. Caching tool schemas at startup should immediately drop response time from 10-15s to 1-2s.

**Testing Strategy**:
1. Add timing logs to identify bottleneck
2. Implement tool caching
3. Test with simple query ("Hi")
4. Measure improvement
5. Continue optimizing based on data
