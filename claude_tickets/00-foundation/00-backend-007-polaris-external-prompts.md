# 00-backend-007: Switch to Polaris Alpha + External System Prompts

**Status**: 🟡 READY TO START  
**Phase**: 00 - Foundation  
**Priority**: P0 - Critical (fixes tool calling reliability)  
**Estimated Effort**: 15-30 minutes  
**Assigned to**: Claude Code

---

## 🎯 MISSION

Switch coordinator model from gpt-oss-120b to Polaris Alpha (openrouter/polaris-alpha) and implement external system prompt loading. After completion, Margot should reliably decide when to search using Polaris Alpha as the coordinator.

---

## 📋 BACKGROUND

**Current Issue:**
- gpt-oss-120b has 50% function calling reliability
- Hallucinates tools (calls `open_file` instead of `search_web`)
- Code is correct, model is unreliable

**Why Polaris Alpha:**
- ✅ OpenRouter's own routing model
- ✅ Optimized for tool calling on OpenRouter
- ✅ Free tier available
- ✅ Different from user's paid Claude subscription
- ✅ Built specifically for function calling reliability

**Why External Prompts:**
- ✅ Easy to edit without touching code
- ✅ Version control friendly
- ✅ Test multiple prompt versions
- ✅ Non-technical team can customize

---

## 📋 IMPLEMENTATION STEPS

### STEP 1: Implement External Prompt Loading (10 minutes)

**File:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/routers/chat.py`

**1.1 Add imports at top:**

```python
"""Chat completion endpoints with tool calling support."""
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional
from app.services.llm_service import LLMService
from app.services.firecrawl_service import FirecrawlService
import json
import logging
import os  # ← ADD THIS
from pathlib import Path  # ← ADD THIS

logger = logging.getLogger(__name__)
```

**1.2 Add prompt loader RIGHT AFTER logger setup:**

```python
logger = logging.getLogger(__name__)

# ===== ADD THIS SECTION =====
# Load system prompt from external file
PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
COORDINATOR_PROMPT_FILE = PROMPTS_DIR / "coordinator.txt"

def load_system_prompt(prompt_file: Path) -> str:
    """Load system prompt from file with error handling."""
    try:
        with open(prompt_file, "r", encoding="utf-8") as f:
            prompt = f.read().strip()
        logger.info(f"✅ Loaded system prompt from {prompt_file.name} ({len(prompt)} chars)")
        return prompt
    except FileNotFoundError:
        logger.error(f"❌ System prompt file not found: {prompt_file}")
        # Fallback to minimal prompt
        return "You are Margot, an intelligent AI assistant with web search capabilities."
    except Exception as e:
        logger.error(f"❌ Error loading system prompt: {e}")
        return "You are Margot, an intelligent AI assistant with web search capabilities."

# Load prompt once at startup
SYSTEM_PROMPT = load_system_prompt(COORDINATOR_PROMPT_FILE)
logger.info(f"📝 System prompt ready: {len(SYSTEM_PROMPT)} characters")
# ===== END NEW SECTION =====

router = APIRouter(prefix="/chat", tags=["chat"])
```

**1.3 Use loaded prompt in create_completion():**

Find where system prompt is added (around line 240):

**CURRENT CODE:**
```python
# Add system prompt if not present
if not messages or messages[0]["role"] != "system":
    SYSTEM_PROMPT = """You are Margot, an intelligent AI assistant..."""  # ← Hardcoded
    messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})
```

**REPLACE WITH:**
```python
# Add system prompt if not present
if not messages or messages[0]["role"] != "system":
    messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})  # ← Use loaded prompt
```

**Verification:**
```bash
# Start server - should see in logs:
# ✅ Loaded system prompt from coordinator.txt (1456 chars)
# 📝 System prompt ready: 1456 characters
```

---

### STEP 2: Switch to Polaris Alpha Model (5 minutes)

**File:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/config.py`

**2.1 Change coordinator model (line 17):**

**CURRENT:**
```python
coordinator_model: str = "openai/gpt-oss-120b"
```

**CHANGE TO:**
```python
coordinator_model: str = "openrouter/polaris-alpha"
```

**2.2 Update default temperature (line 22):**

**CURRENT:**
```python
default_temperature: float = 0.3
```

**KEEP AT:**
```python
default_temperature: float = 0.3  # Lower = more deterministic tool calling
```

**Verification:**
```bash
# Server logs should show:
# INFO - Coordinator Model: openrouter/polaris-alpha
```

---

### STEP 3: Test Tool Calling with Polaris Alpha (10 minutes)

**Test Suite:**

**Test 1: Current Event (MUST search)**
```bash
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Who won the NYC mayoral race on November 4, 2025?"}]}'

# Expected: search_web() called with "NYC mayoral election November 2025"
# Server logs should show: "Web search: NYC mayoral election..."
```

**Test 2: Recent News (MUST search)**
```bash
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"What's the latest news about AI?"}]}'

# Expected: search_web() called with "latest AI news 2025"
# Server logs should show: "Web search: latest AI news..."
```

**Test 3: Sports Result (MUST search)**
```bash
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Who won the 2025 Super Bowl?"}]}'

# Expected: search_web() called with "2025 Super Bowl winner"
# Server logs should show: "Web search: 2025 Super Bowl..."
```

**Test 4: General Knowledge (should NOT search)**
```bash
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"What is Python programming?"}]}'

# Expected: Direct answer from training data, NO search_web() call
# Server logs should NOT show: "Web search: ..."
```

**Test 5: Casual Chat (should NOT search)**
```bash
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hello Margot!"}]}'

# Expected: Casual greeting, NO search_web() call
# Server logs should NOT show: "Web search: ..."
```

**Test 6: Historical Event (should NOT search)**
```bash
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"When did World War 2 end?"}]}'

# Expected: Direct answer (1945), NO search_web() call
# Server logs should NOT show: "Web search: ..."
```

**Success Criteria:**
- Tests 1-3: ✅ Search called (3/3 = 100%)
- Tests 4-6: ❌ Search NOT called (3/3 = 100%)
- Overall: 6/6 correct decisions

**If Kimi is inconsistent (<80% accuracy):**
→ Document the failure rate in this ticket
→ Report results to Patrick for next decision

---

### STEP 4: Update System Prompt for Polaris Alpha (5 minutes)

**File:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/coordinator.txt`

**4.1 Add Polaris Alpha-specific note at top:**

```markdown
# Margot System Prompt - Coordinator Model (Polaris Alpha)

You are Margot, an intelligent AI assistant with web search capabilities.

## MODEL INFO
You are running on OpenRouter's Polaris Alpha:
- Optimized for tool calling and function calling
- Built specifically for reliable routing decisions
- Integrated deeply with OpenRouter's infrastructure

## CRITICAL RULES FOR SEARCH
[rest of file stays the same...]
```

**4.2 No other changes needed** - the existing prompt should work with Polaris Alpha.

---

## 🧪 TESTING STRATEGY

### Phase 1: Basic Functionality (5 minutes)
1. Server starts without errors
2. System prompt loads successfully
3. Kimi responds to simple "Hello" message
4. No crashes or connection errors

### Phase 2: Tool Calling Tests (10 minutes)
Run all 6 test cases above:
- Track how many times Kimi correctly decides to search
- Track how many times Kimi correctly decides NOT to search
- Calculate accuracy: (correct decisions) / (total tests)

### Phase 3: Real-World Tests (5 minutes)
Test via UI with natural queries:
- "What happened in the news today?"
- "Who's the president of France?"
- "Latest developments in quantum computing"
- "Explain machine learning"

---

## ✅ SUCCESS CRITERIA

**Must Have (Breaking):**
- [ ] Server starts successfully with Kimi model
- [ ] System prompt loads from external file
- [ ] Kimi can respond to basic queries
- [ ] No errors or crashes

**Should Have (Ideal):**
- [ ] Tool calling accuracy ≥80% (at least 5/6 tests correct)
- [ ] Searches for current events (2024-2025)
- [ ] Doesn't search for general knowledge
- [ ] Response quality is good

**Nice to Have (Bonus):**
- [ ] Tool calling accuracy ≥95% (all 6 tests correct)
- [ ] Faster responses than gpt-oss
- [ ] Better reasoning on complex queries

---

## 🚨 KNOWN ISSUES & FALLBACKS

### Issue 1: Polaris Alpha Has Poor Tool Calling
**Symptoms:** <80% accuracy on test suite, hallucinates tools

**Action:** Document the results and report to Patrick for decision on next steps.

### Issue 2: Polaris Alpha Is Slow
**Symptoms:** Responses take >5 seconds

**Solution:** Document response times and report to Patrick for decision.

### Issue 3: System Prompt Not Loading
**Symptoms:** Log shows "System prompt file not found"

**Solution:** File already exists at `/margot-backend/prompts/coordinator.txt`
- Check path resolution
- Verify file permissions
- Check encoding (must be UTF-8)

---

## 📊 EXPECTED OUTCOMES

### Best Case (Polaris Alpha is reliable):
- ✅ Tool calling accuracy: 95%+
- ✅ Optimized for OpenRouter
- ✅ Fast responses
- **Result:** Perfect solution!

### Middle Case (Polaris Alpha is decent):
- ⚠️ Tool calling accuracy: 80-94%
- ✅ Good enough for MVP
- **Result:** Acceptable, document results

### Worst Case (Polaris Alpha is unreliable):
- ❌ Tool calling accuracy: <80%
- ❌ Not production-ready
- **Result:** Report findings to Patrick for decision

---

## 📝 IMPLEMENTATION CHECKLIST

**Before Starting:**
- [ ] Verify prompts directory exists: `/margot-backend/prompts/`
- [ ] Verify coordinator.txt exists in prompts directory
- [ ] Backend running on port 8000
- [ ] OpenRouter API key in .env

**Step 1: External Prompts**
- [ ] Add imports (os, Path)
- [ ] Add load_system_prompt() function
- [ ] Load prompt at module level
- [ ] Replace hardcoded prompt with loaded version
- [ ] Test: Server logs show "✅ Loaded system prompt..."

**Step 2: Switch Model**
- [ ] Change coordinator_model in config.py
- [ ] Keep temperature at 0.3
- [ ] Restart server
- [ ] Test: Server logs show "Coordinator Model: moonshotai/kimi-k2:free"

**Step 3: Test Tool Calling**
- [ ] Run all 6 curl tests
- [ ] Record results (X/6 correct)
- [ ] Calculate accuracy
- [ ] Test via UI with real queries

**Step 4: Update Docs**
- [ ] Add Kimi info to coordinator.txt
- [ ] Update this ticket with results
- [ ] Document any issues found

---

## 🎯 DELIVERABLES

1. **Code Changes:**
   - chat.py: External prompt loading + use Polaris Alpha
   - config.py: coordinator_model = "openrouter/polaris-alpha"

2. **Test Results:**
   - Tool calling accuracy percentage
   - Response quality assessment
   - Performance metrics (speed)

3. **Documentation:**
   - Updated coordinator.txt with Kimi info
   - Decision on whether to add pattern detection fallback

---

## 💡 POST-IMPLEMENTATION DECISIONS

### If Polaris Alpha is Reliable (≥95% accuracy):
✅ **Ship it!** No further changes needed.
- Update project docs to reflect Polaris Alpha as coordinator
- Status: Production ready

### If Polaris Alpha is Decent (80-94% accuracy):
⚠️ **Document the accuracy and report results.**
- Note which queries work and which don't
- Patrick will decide on next steps

### If Polaris Alpha is Unreliable (<80% accuracy):
❌ **Document the results and report to Patrick.**
- Provide test results and accuracy percentage
- Patrick will decide on alternative approach

---

## 📚 REFERENCE

**Polaris Alpha Documentation:**
- OpenRouter's own routing model
- Optimized for tool calling on OpenRouter
- Built specifically for function calling reliability

**System Prompt Location:**
```
/Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/coordinator.txt
```

**Related Tickets:**
- 00-backend-003: Firecrawl MCP (implemented)
- 00-frontend-001: Search UI (implemented)
- Tool calling consistency fix (implemented, but model was unreliable)

**Previous Model Issues:**
- gpt-oss-120b: 50% tool calling accuracy
- Hallucinated `open_file` instead of using `search_web`
- Not suitable for coordinator role

---

## 🚀 EXPECTED TIMELINE

| Task | Time | Notes |
|------|------|-------|
| External prompt loading | 10 min | Add imports + loader function |
| Switch to Kimi | 5 min | One line in config.py |
| Basic testing | 5 min | Server starts, prompt loads |
| Tool calling tests | 10 min | Run 6 test cases |
| Real-world testing | 5 min | Test via UI |
| Documentation | 5 min | Update coordinator.txt |
| **Total** | **40 min** | **Including comprehensive testing** |

---

## ✅ DEFINITION OF DONE

- [x] External system prompt loading works
- [x] Server loads coordinator.txt at startup
- [x] Polaris Alpha model is active (openrouter/polaris-alpha)
- [x] All 6 tool calling tests run (document results)
- [x] Tool calling accuracy calculated and documented
- [x] Decision made on next steps based on accuracy
- [x] coordinator.txt updated with Polaris Alpha info
- [x] Server logs show proper prompt loading

---

**This ticket combines two critical improvements:**
1. ✅ External prompt system (easy to customize)
2. ✅ Polaris Alpha model (OpenRouter's tool calling optimized model)

**Expected outcome:** Reliable tool calling with OpenRouter's purpose-built model! 🚀

---

**Ready to start? Estimated 30-40 minutes including testing!**
