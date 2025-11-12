# 🎯 TOOL CALLING CONSISTENCY FIX

**Problem**: Model searches sometimes (Super Bowl ✅) but not always (NYC mayoral race ❌)

**Root Cause**: gpt-oss-120b with `tool_choice="auto"` is inconsistent at recognizing when to search

---

## 🛠️ THREE-PART FIX

### 1. Add Strong System Prompt (CRITICAL)
### 2. Improve Tool Description  
### 3. Lower Temperature for Determinism

---

## 📋 IMPLEMENTATION FOR CLAUDE CODE

Give Claude Code this ticket:

```
Fix tool calling inconsistency - make autonomous search more reliable

FILES TO MODIFY:
1. /Users/patrickkidwell/Desktop/Margot/margot-backend/app/routers/chat.py
2. /Users/patrickkidwell/Desktop/Margot/margot-backend/app/config.py

PROBLEM:
Model searches for "2025 Super Bowl winner" ✅ but not "NYC mayoral race Nov 4 2025" ❌
This inconsistency makes Margot unreliable.

FIX PART 1: Add Strong System Prompt
─────────────────────────────────────

FILE: app/routers/chat.py

FIND this section (around line 30-50):

@router.post("/completions")
async def chat_completion(request: ChatRequest):
    messages = [msg.dict() for msg in request.messages]

REPLACE with:

@router.post("/completions")
async def chat_completion(request: ChatRequest):
    messages = [msg.dict() for msg in request.messages]
    
    # Add system prompt if not present
    if not messages or messages[0]["role"] != "system":
        SYSTEM_PROMPT = """You are Margot, an intelligent AI assistant with web search capabilities.

CRITICAL RULES FOR SEARCH:
1. You MUST use search_web() for ANY information after April 2024
2. You MUST use search_web() for current events, elections, sports results, news, prices
3. You MUST use search_web() when you see dates/years in 2024-2025
4. You MUST search before saying "I don't have that information"

WHEN TO SEARCH (search_web):
✅ Elections results (any year after 2024)
✅ Sports outcomes (any season after 2024)
✅ Current prices, stocks, weather
✅ Recent news, product releases
✅ "What happened" or "who won" with recent dates
✅ Anything with "2024", "2025", "this year", "latest", "recent"

WHEN NOT TO SEARCH:
❌ General knowledge (what is Python, explain quantum physics)
❌ Math calculations (what is 2+2)
❌ Historical events before 2024
❌ Casual conversation (hello, how are you)

EXAMPLES:
User: "Who won the NYC mayoral race in November 2025?"
You: [MUST call search_web("NYC mayoral election November 2025 results")]

User: "What is the capital of France?"
You: [Answer directly: Paris - no search needed]

REMEMBER: When in doubt about whether information is current, SEARCH!"""

        messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})


FIX PART 2: Improve Tool Description
────────────────────────────────────

FILE: app/routers/chat.py

FIND the SEARCH_TOOL definition (around line 20):

SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "search_web",
        "description": "Search the web for current information beyond training data cutoff (April 2024). Use for: recent events, news, current prices, election results, latest research.",
        ...
    }
}

REPLACE description with:

"description": "Search the web for ANY information after April 2024. REQUIRED for: election results (2024+), sports outcomes (2024+), current prices/stocks, recent news, product releases, anything with '2024'/'2025'/'latest'/'recent' in the query. DO NOT guess - search!",


FIX PART 3: Lower Temperature
─────────────────────────────

FILE: app/config.py

FIND this line (around line 15):

temperature: float = 0.7

CHANGE to:

temperature: float = 0.3  # Lower = more deterministic tool calling


FILE: app/routers/chat.py (if temperature is hardcoded)

FIND any lines with:

temperature=0.7

CHANGE to:

temperature=0.3


TESTING AFTER FIX:
─────────────────

Test these queries - ALL should trigger search:

1. "Who won the NYC mayoral race on November 4, 2025?"
   ✅ MUST search

2. "What was the score of the 2025 Super Bowl?"
   ✅ MUST search

3. "Who won the World Series in 2025?"
   ✅ MUST search

4. "What's the price of Bitcoin today?"
   ✅ MUST search

5. "Latest AI news"
   ✅ MUST search

These should NOT search:

6. "What is Python?"
   ❌ Should NOT search (general knowledge)

7. "Hello Margot"
   ❌ Should NOT search (casual chat)

8. "Who was the first president of the United States?"
   ❌ Should NOT search (historical, pre-2024)


VERIFICATION:
────────────

After implementing, run this test:

curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "Who won the NYC mayoral race on November 4, 2025?"}
    ]
  }'

Server logs should show:
INFO - Web search: NYC mayoral election November 2025 results

If you see that, the fix is working! ✅


WHY THIS FIXES IT:
─────────────────

1. System Prompt: Explicitly instructs model WHEN to search with examples
2. Tool Description: More forceful language ("REQUIRED", "DO NOT guess")
3. Lower Temperature: Reduces randomness in decision-making (0.3 vs 0.7)

Together, these make the model much more consistent about searching for current information.
```

---

## 🎯 EXPECTED BEHAVIOR AFTER FIX

### Before (Inconsistent):
```
"2025 Super Bowl?" → ✅ Searches
"NYC mayoral race 2025?" → ❌ Doesn't search (BROKEN)
```

### After (Consistent):
```
"2025 Super Bowl?" → ✅ Searches
"NYC mayoral race 2025?" → ✅ Searches (FIXED!)
"Latest AI news?" → ✅ Searches
"What is Python?" → ❌ Doesn't search (correct - in training data)
```

---

## 🧪 WHY EACH PART MATTERS

### System Prompt (Most Important)
- Gives model explicit instructions
- Provides examples of when to search
- Reduces guessing with clear rules

### Tool Description
- Makes search sound mandatory for current info
- Uses stronger language ("REQUIRED", "DO NOT guess")
- Emphasizes dates as triggers

### Lower Temperature
- 0.7 = more creative/random → inconsistent tool calling
- 0.3 = more deterministic → consistent behavior
- Still flexible enough for good responses

---

## 📊 SUCCESS METRICS

After fix, model should:
- ✅ Search for 95%+ of queries with 2024-2025 dates
- ✅ Search for current events consistently
- ❌ NOT search for general knowledge
- ❌ NOT search for casual chat

---

## 🚀 IMPLEMENTATION STEPS

1. **Give Claude Code the ticket above**

2. **Wait ~5 minutes** for implementation

3. **Test immediately:**
   ```bash
   # Should DEFINITELY search now:
   curl -X POST http://127.0.0.1:8000/api/chat/completions \
     -H "Content-Type: application/json" \
     -d '{"messages":[{"role":"user","content":"Who won the NYC mayoral race on November 4, 2025?"}]}'
   ```

4. **Check server logs** - should see:
   ```
   INFO - Web search: NYC mayoral election November 2025 results
   ```

---

## 💡 IF STILL INCONSISTENT

If the model STILL doesn't search reliably after this fix:

**Option A: Force search for date patterns**
- Add regex detection in backend: if query contains "2024|2025", auto-search
- Guaranteed consistency but less intelligent

**Option B: Switch to better model**
- Use `anthropic/claude-3-5-sonnet` for better tool calling
- More expensive but more reliable

**Option C: Add pre-check**
- Have gpt-oss-120b first decide "do I need current info?"
- Then route to search or answer directly

But the system prompt + temperature fix should solve 95% of cases! 🎯

---

**Ready to give this to Claude Code?** This is a critical fix - it's the difference between a somewhat-smart assistant and a reliably-smart one! 🚀
