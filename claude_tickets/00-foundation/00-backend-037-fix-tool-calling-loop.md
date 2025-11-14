# Backend-037: Fix Tool Calling Loop - Use Conversation History for Calculations

**Status:** Ready for Implementation  
**Priority:** High (Wastes API calls, hits iteration limit)  
**Assignee:** Claude Code  
**Created:** 2024-11-13  
**Category:** Backend / Prompting

---

## Problem

When asked to calculate metrics from data already in conversation history, the LLM enters a **tool-calling loop** instead of doing simple math:

**What Happened:**
```
User: "What was Gate Depot's average order value from Oct 25 to Nov 13, 2025?"

LLM already has in context:
- Revenue: $99,813.33
- Transactions: 143
- Simple calculation: $99,813.33 ÷ 143 = $698.04

What LLM did:
- Iteration 1: Called gcloud_find_ga4_property("gatedepot") ❌
- Iteration 2: Called gcloud_find_ga4_property("341922028") ❌
- Iterations 3-7: More redundant tool calls ❌
- Hit MAX_TOOL_ITERATIONS limit (7)
- Never answered the question!
```

**Root Cause:**
The prompt says "WHEN NOT to Search: Math calculations" but this only applies to web search, not GA4 tools. The LLM doesn't understand it should use conversation history for calculations.

---

## Solution

### Add "USE CONVERSATION HISTORY FIRST" Section to Prompt

**File:** `prompts/coordinator.txt`  
**Location:** After the MODEL INFO section, before TOOL USAGE PHILOSOPHY

**Add This Section:**
```markdown
## [CRITICAL] USE CONVERSATION HISTORY FIRST!

**BEFORE calling ANY tools, check if you already have the information!**

### When to USE conversation history (NO tools needed):

**Calculations from existing data:**
```
User: "What's the average order value?"
[You just returned: Revenue $99,813, Transactions 143]
✅ Calculate: $99,813 ÷ 143 = $698.04
❌ DO NOT call tools again!
```

**Follow-up questions:**
```
User: "What was Gate Depot's revenue last week?"
[You just returned: $99,813]
User: "And how many transactions?"
[You just returned: 143 transactions]
✅ Answer from conversation history
❌ DO NOT call tools again!
```

**Comparisons from recent data:**
```
User: "Compare Gate Depot and Light Exports revenue"
[You have both numbers from recent queries]
✅ Compare the numbers you already have
❌ DO NOT fetch data again!
```

**Simple arithmetic:**
```
User: "What's the percentage increase?"
User: "What's the average per day?"
User: "How much is that per transaction?"
✅ Calculate from data in conversation
❌ DO NOT call tools for basic math!
```

### When to CALL tools (new data needed):

**First time asking:**
```
User: "What was Gate Depot's revenue last week?"
[No revenue data in conversation]
✅ Call gcloud_run_report
```

**Different time period:**
```
[You have Oct 25-Nov 13 data]
User: "What about November 1-13?"
✅ Call gcloud_run_report with new dates
```

**Different property:**
```
[You have Gate Depot data]
User: "What about Light Exports?"
✅ Call gcloud_run_report for Light Exports
```

**Different metrics:**
```
[You have revenue and transactions]
User: "How many active users?"
✅ Call gcloud_run_report with activeUsers metric
```

### CRITICAL RULES:

1. **CHECK CONVERSATION HISTORY FIRST** - Look at your previous responses!
2. **DO SIMPLE MATH** - If you have the numbers, just calculate!
3. **DON'T REPEAT TOOL CALLS** - If you just fetched data, don't fetch it again!
4. **ONE ANSWER = ONE TOOL CALL** - Most queries should use at most 1-2 tool calls!

### Examples of CORRECT Behavior:

**Example 1: Calculation from existing data**
```
Assistant: [Returns] "Gate Depot revenue: $99,813 from 143 transactions"
User: "What's the average order value?"
✅ Assistant: "The average order value is $698.04 ($99,813 ÷ 143)"
❌ Assistant: [Calls gcloud_run_report again] ← WRONG!
```

**Example 2: Follow-up question**
```
Assistant: [Returns] "Gate Depot had 143 transactions"
User: "And what was the revenue?"
✅ If revenue was in the previous response → Answer directly
❌ Call tools if revenue was NOT in previous response
```

**Example 3: Multiple calculations**
```
User: "Show me revenue, transactions, and calculate AOV"
✅ Call gcloud_run_report once with [revenue, transactions]
✅ Calculate AOV from the response: revenue ÷ transactions
❌ Call gcloud_run_report three times ← WRONG!
```

---

## WHEN NOT to Use Tools

**NEVER call tools for:**
- ✅ Simple arithmetic (addition, subtraction, multiplication, division)
- ✅ Percentages from numbers you already have
- ✅ Averages from data you already returned
- ✅ Comparisons between numbers in conversation history
- ✅ Reformatting data you already have
- ✅ Follow-up questions about data you just provided

**Example - WRONG behavior:**
```
User: "Revenue from Oct 25-Nov 13?"
Assistant: [Calls tool] "$99,813"
User: "How much is that per day?"
Assistant: [Calls tool AGAIN] ← ❌ WRONG! Just divide $99,813 by 20 days!
```

**Example - CORRECT behavior:**
```
User: "Revenue from Oct 25-Nov 13?"
Assistant: [Calls tool] "$99,813"
User: "How much is that per day?"
Assistant: "$99,813 ÷ 20 days = $4,990.65 per day" ← ✅ CORRECT!
```
```

---

## Implementation Steps

### Step 1: Add Section to Prompt

**File:** `prompts/coordinator.txt`

1. Find the line after "## MODEL INFO" section (~line 20-30)
2. Insert the new "USE CONVERSATION HISTORY FIRST" section
3. Place it BEFORE the "## TOOL USAGE PHILOSOPHY" section
4. This makes it high priority - LLM sees it early

### Step 2: Update Tool Usage Philosophy

**File:** `prompts/coordinator.txt`  
**Find:** "## TOOL USAGE PHILOSOPHY" section

**Add this at the end:**
```markdown
**REMEMBER:**
- Most queries should need 0-2 tool calls
- If you find yourself making 3+ tool calls, you're probably overthinking
- Check conversation history before calling ANY tool!
```

### Step 3: Restart Backend

```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
uvicorn app.main:app --reload
```

---

## Verification Tests

### Test 1: AOV Calculation (The Original Issue)
```
Setup:
User: "What was Gate Depot's revenue from Oct 25 to Nov 13, 2025?"
Margot: [Returns] "$99,813.33 from 143 transactions"

Then ask:
User: "What's the average order value?"

Expected behavior:
✅ Margot calculates: $99,813.33 ÷ 143 = $698.04
✅ Response: "The average order value was $698.04"
✅ Tool calls: 0 (uses data from conversation)
✅ Completes in iteration 1 (no tool loop)

Logs should show:
✅ NO tool calls for the AOV question
✅ Response generated directly from conversation history
✅ Total iterations: 1 (not 7)
```

### Test 2: Per-Day Calculation
```
Setup: Same as Test 1

Then ask:
User: "How much revenue per day?"

Expected behavior:
✅ Margot calculates: $99,813.33 ÷ 20 days = $4,990.67/day
✅ Tool calls: 0
✅ Iterations: 1
```

### Test 3: Percentage Calculation
```
Setup:
User: "Gate Depot revenue Oct 25-Nov 13: $99,813"
User: "Light Exports revenue Oct 25-Nov 13: $52,000"

Then ask:
User: "What percentage is Gate Depot of the total?"

Expected behavior:
✅ Margot calculates: $99,813 ÷ ($99,813 + $52,000) = 65.7%
✅ Tool calls: 0
✅ Uses data from conversation history
```

### Test 4: Comparison
```
Setup: Same as Test 3

Then ask:
User: "Which had more revenue?"

Expected behavior:
✅ Margot answers: "Gate Depot had more revenue ($99,813 vs $52,000)"
✅ Tool calls: 0
✅ No redundant data fetching
```

### Test 5: NEW Data Request (Should Still Call Tools)
```
Setup: User asked about Oct 25-Nov 13

Then ask:
User: "What about November 1-13 only?"

Expected behavior:
✅ Margot calls gcloud_run_report (new date range)
✅ Returns new data
✅ This is CORRECT - different time period needs new tool call
```

---

## Expected Impact

### Before Fix (Tool Loop):
```
User: "What's the average order value?"
[LLM has: Revenue $99,813, Transactions 143]

Margot's behavior:
- Iteration 1: gcloud_find_ga4_property ❌
- Iteration 2: gcloud_find_ga4_property again ❌
- Iterations 3-7: More redundant calls ❌
- Hit MAX_TOOL_ITERATIONS limit
- No answer provided

Result: 7 iterations, 5+ tool calls, no answer
```

### After Fix (Direct Calculation):
```
User: "What's the average order value?"
[LLM has: Revenue $99,813, Transactions 143]

Margot's behavior:
- Iteration 1: Calculate $99,813 ÷ 143 = $698.04 ✅
- Return answer ✅

Result: 1 iteration, 0 tool calls, immediate answer
```

### Improvements:
- 🚀 7 iterations → 1 iteration (86% reduction)
- 💰 5+ tool calls → 0 tool calls (100% reduction in waste)
- ✅ No answer → Correct answer
- ⚡ Faster responses (no API latency)
- 💵 Lower costs (no unnecessary API calls)

---

## Additional Benefits

### Cost Savings:
```
Before: 
- Query 1: Fetch data (1 tool call)
- Query 2: Calculate AOV (5 tool calls) ❌
- Total: 6 tool calls

After:
- Query 1: Fetch data (1 tool call)
- Query 2: Calculate AOV (0 tool calls) ✅
- Total: 1 tool call

Savings: 83% reduction in tool calls!
```

### Improved User Experience:
```
Before: 
User: "What's the AOV?"
[Wait 10-15 seconds while LLM loops]
Margot: [No answer, hit iteration limit]

After:
User: "What's the AOV?"
[Instant response]
Margot: "$698.04"
```

### Prevents Other Issues:
This fix also helps with:
- Multiple follow-up questions in same conversation
- Comparison queries
- Percentage calculations
- Any arithmetic on existing data

---

## Root Cause Analysis

### Why This Happened:

1. **No explicit guidance on conversation history**
   - Prompt didn't tell LLM to check previous responses
   - LLM defaulted to calling tools for any data request

2. **"WHEN NOT to Search" only applied to web search**
   - Said don't search for math
   - But didn't say don't use GA4 tools for math!

3. **No examples of calculation behavior**
   - Prompt showed tool-calling examples
   - Didn't show "calculate from context" examples

4. **tool_choice was set incorrectly**
   - Might have been forcing tool use even when not needed
   - Need to investigate tool_choice logic in chat.py

### Prevention Going Forward:

1. ✅ Always provide conversation history examples
2. ✅ Distinguish "get new data" from "calculate from existing data"
3. ✅ Add examples of both tool-using and non-tool-using queries
4. ✅ Make "check context first" rule explicit and early in prompt

---

## Files Modified
- ✅ `prompts/coordinator.txt` - Added "USE CONVERSATION HISTORY FIRST" section
- ✅ `prompts/coordinator.txt` - Updated "TOOL USAGE PHILOSOPHY" section

## Completion Criteria
- [ ] "USE CONVERSATION HISTORY FIRST" section added
- [ ] Section placed BEFORE "TOOL USAGE PHILOSOPHY" (high priority)
- [ ] Examples of calculation vs new data queries included
- [ ] CRITICAL RULES list added
- [ ] Backend restarted
- [ ] Test 1 passes: AOV calculated without tools
- [ ] Test 2 passes: Per-day calculated without tools
- [ ] Test 3 passes: Percentage calculated without tools
- [ ] Test 4 passes: Comparison from history
- [ ] Test 5 passes: New data request still calls tools
- [ ] Logs show 0 tool calls for calculation queries
- [ ] No MAX_TOOL_ITERATIONS warnings

---

## Success Metrics

**Tool Call Efficiency:**
```
Before: 6 tool calls for data + calculation
After:  1 tool call for data only
Improvement: 83% reduction in unnecessary calls
```

**Iteration Efficiency:**
```
Before: 7 iterations (hit limit)
After:  1 iteration per query
Improvement: 86% reduction
```

**Answer Rate:**
```
Before: Hit iteration limit, no answer
After:  Immediate correct answer
Improvement: 100% success rate
```

**User Experience:**
```
Before: 10-15 second wait, then failure
After:  Instant response with correct answer
```

This fix makes Margot **smart about using conversation history** instead of wastefully calling tools it doesn't need! 🧠
