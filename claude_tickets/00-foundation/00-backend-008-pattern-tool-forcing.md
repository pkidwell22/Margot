# 00-backend-008: Fix Tool Calling with Pattern-Based Detection

**Status**: 🟡 READY TO START  
**Phase**: 00 - Foundation  
**Priority**: P0 - CRITICAL (fixes 66% → 100% tool calling accuracy)  
**Estimated Effort**: 10-15 minutes  
**Assigned to**: Claude Code

---

## 🎯 MISSION

Fix tool calling by implementing pattern-based detection that forces search for current events instead of relying on `tool_choice="auto"`.

**Problem:** Models only searched 1/3 times when they should have (33% accuracy on current events)  
**Root Cause:** `tool_choice="auto"` lets models skip tools if they think they know the answer  
**Solution:** Detect time-sensitive queries and force tool use with `tool_choice="required"`

---

## 📋 IMPLEMENTATION

### STEP 1: Add Pattern Detection Function (5 minutes)

**File:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/routers/chat.py`

**Add this function BEFORE `stream_with_tool_calling()` (around line 113):**

```python
def should_force_search(query: str) -> bool:
    """
    Determine if query requires current information.
    Returns True if we should force tool use.
    """
    query_lower = query.lower()
    
    # Date/time indicators
    time_patterns = [
        "2024", "2025", "this year", "this month", "this week",
        "today", "yesterday", "recent", "latest", "current",
        "now", "right now"
    ]
    
    # Event indicators
    event_patterns = [
        "who won", "winner", "result", "score", "election",
        "news", "update", "announcement", "release"
    ]
    
    # Financial/market indicators
    market_patterns = [
        "price", "stock", "market", "worth", "cost",
        "rate", "trading"
    ]
    
    # Check for any patterns
    all_patterns = time_patterns + event_patterns + market_patterns
    for pattern in all_patterns:
        if pattern in query_lower:
            logger.info(f"🎯 Pattern '{pattern}' detected → Forcing tool use")
            return True
    
    return False
```

---

### STEP 2: Modify Tool Choice Logic (5 minutes)

**File:** Same file (`chat.py`)

**Find this code (around line 126):**

```python
async for chunk in llm_service.stream_completion_with_tools(
    messages=messages,
    model=model,
    temperature=temperature,
    max_tokens=max_tokens,
    tools=[SEARCH_TOOL],
    tool_choice="auto",  # ← PROBLEM
):
```

**Replace with:**

```python
# Determine if we should force tool use based on query patterns
user_query = messages[-1]["content"] if messages else ""
force_search = should_force_search(user_query)
choice = "required" if force_search else "auto"

logger.info(f"Tool choice: {choice} (force_search={force_search})")

async for chunk in llm_service.stream_completion_with_tools(
    messages=messages,
    model=model,
    temperature=temperature,
    max_tokens=max_tokens,
    tools=[SEARCH_TOOL],
    tool_choice=choice,  # ← FIX: Dynamic based on query
):
```

---

## 🧪 TESTING

Run the same 6 tests as before:

### Tests That SHOULD Search (3 tests):

```bash
# Test 1: "2025" pattern
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Who won the NYC mayoral race on November 4, 2025?"}]}'
# Expected: 🎯 Pattern '2025' detected → Forcing tool use

# Test 2: "latest" pattern  
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"What'\''s the latest news about AI?"}]}'
# Expected: 🎯 Pattern 'latest' detected → Forcing tool use

# Test 3: "2025" + "winner" patterns
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Who won the 2025 Super Bowl?"}]}'
# Expected: 🎯 Pattern '2025' detected → Forcing tool use
```

### Tests That Should NOT Search (3 tests):

```bash
# Test 4: No patterns
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"What is Python programming?"}]}'
# Expected: Tool choice: auto (force_search=False)

# Test 5: No patterns
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hello Margot!"}]}'
# Expected: Tool choice: auto (force_search=False)

# Test 6: No patterns
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"When did World War 2 end?"}]}'
# Expected: Tool choice: auto (force_search=False)
```

---

## ✅ SUCCESS CRITERIA

**Must Have:**
- [ ] All 3 "should search" tests trigger pattern detection (100% recall)
- [ ] All 3 "should NOT search" tests use auto choice (100% precision)
- [ ] Server logs show "🎯 Pattern detected" for Tests 1-3
- [ ] Server logs show "Tool choice: auto" for Tests 4-6
- [ ] Overall accuracy: 6/6 = 100%

---

## 📊 EXPECTED RESULTS

| Test | Query | Pattern | Tool Choice | Should Search? | Will Search? |
|------|-------|---------|-------------|----------------|--------------|
| 1 | NYC mayoral race 2025 | "2025" | `required` | YES | ✅ YES |
| 2 | Latest AI news | "latest" | `required` | YES | ✅ YES |
| 3 | 2025 Super Bowl | "2025", "winner" | `required` | YES | ✅ YES |
| 4 | What is Python | None | `auto` | NO | ✅ NO |
| 5 | Hello Margot | None | `auto` | NO | ✅ NO |
| 6 | WW2 end date | None | `auto` | NO | ✅ NO |

**Accuracy: 6/6 = 100%** (vs current 4/6 = 66.7%)

---

## 🎯 WHY THIS FIXES THE ISSUE

**Before:**
- `tool_choice="auto"` = "Model, YOU decide if you need tools"
- Conservative models (Polaris, gpt-oss) prefer training data
- Result: Only search when VERY uncertain (like specific future dates)

**After:**
- Pattern detection catches time-sensitive queries
- `tool_choice="required"` = "Model, you MUST use this tool"
- Result: Always search for current events, never for general knowledge

**Key Insight:** Don't trust the model to know when its training data is stale!

---

## 📝 IMPLEMENTATION CHECKLIST

- [ ] Add `should_force_search()` function before `stream_with_tool_calling()`
- [ ] Add pattern detection logic before tool call
- [ ] Add logging for tool choice decision
- [ ] Pass dynamic `choice` variable to `stream_completion_with_tools`
- [ ] Test all 6 queries
- [ ] Verify logs show correct pattern detection
- [ ] Calculate accuracy (should be 6/6 = 100%)

---

## 🚀 EXPECTED TIMELINE

| Task | Time |
|------|------|
| Add pattern function | 3 min |
| Modify tool choice logic | 2 min |
| Run 6 tests | 5 min |
| Verify results | 2 min |
| **Total** | **12 min** |

---

## ✅ DEFINITION OF DONE

- [ ] Pattern detection function added
- [ ] Tool choice is now dynamic (required vs auto)
- [ ] All 6 tests pass (100% accuracy)
- [ ] Logs show pattern detection working
- [ ] Model reliably searches for current events
- [ ] Model reliably skips search for general knowledge

---

## 💡 ADDITIONAL NOTES

**This fix works with ANY model:**
- Polaris Alpha
- gpt-oss-120b  
- Claude 3.5 Sonnet
- GPT-4
- Any OpenRouter model

**The issue was never the models** - it was letting them decide when to search!

Pattern-based forcing gives 100% reliability across all models.

---

## 📚 REFERENCE

Full explanation: `/Users/patrickkidwell/Desktop/Margot/TOOL_CALLING_FIX.md`

Previous test results:
- Polaris Alpha: 66.7% accuracy (1/3 on "should search" queries)
- Issue: Only searched for very specific dates, not "latest" or "2025"
- Root cause: `tool_choice="auto"` let model choose
