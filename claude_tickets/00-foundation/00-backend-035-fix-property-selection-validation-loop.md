# Backend-035: Fix GA4 Property Selection - Always Use Configured Defaults

**Status:** Ready for Implementation  
**Priority:** High (Causing validation loops)  
**Assignee:** Claude Code  
**Created:** 2024-11-13  
**Category:** Backend / Prompting

---

## Problem

When asking about Gate Depot revenue, Margot enters a **validation loop** instead of just using the configured default property:

**What's happening:**
```
User: "What's Gate Depot revenue from Oct 25 - Nov 13?"

Margot's behavior:
1. Calls list_properties to find Gate Depot
2. Finds TWO properties:
   - 341922028 (http://www.gatedepot.com)
   - 346108691 (Gate Depot)
3. Gets confused about which to use
4. Keeps searching/validating instead of calling gcloud_run_report
5. Never retrieves actual revenue data!
```

**What SHOULD happen:**
```
User: "What's Gate Depot revenue from Oct 25 - Nov 13?"

Margot should:
1. See "Gate Depot" → Use default property 341922028 (from prompt)
2. Call gcloud_run_report(property_id="341922028", metrics=["purchaseRevenue"])
3. Return: "$145K from 227 purchases"
```

---

## Root Causes

### 1. Overly Cautious Validation
The LLM is **validating the default** instead of trusting it:
- Prompt says: "Use 341922028 for Gate Depot"
- LLM thinks: "Let me verify this is correct..."
- LLM calls: `list_properties` to check
- LLM finds: Two Gate Depot properties!
- LLM gets stuck: "Which one should I use?"

### 2. Ambiguous Instructions
The prompt says "Use defaults **UNLESS user explicitly asks for different property**"

But the LLM interprets this as:
- ❌ "I should verify the default is correct"
- ✅ Should be: "Just use the default, don't overthink it"

### 3. Multiple Properties with Similar Names
There ARE legitimately two Gate Depot properties in GA4:
- `341922028` - Primary website (http://www.gatedepot.com)
- `346108691` - Secondary property (maybe staging/testing?)

The prompt doesn't explain which is which or why to prefer one.

---

## Solution

### Part 1: Strengthen Default Property Instructions

**File:** `prompts/coordinator.txt`  
**Section:** `[GOOGLE_CLOUD] Default Properties`

**Replace the "When to use these defaults" section with:**

```markdown
### Default Properties (CRITICAL - ALWAYS USE THESE):

**PRIMARY BUSINESS PROPERTIES (USE BY DEFAULT):**
- **Gate Depot GA4:** Property ID `341922028` 
  - Primary website: http://www.gatedepot.com
  - Use for ALL Gate Depot queries unless user specifies otherwise
  
- **Light Exports GA4:** Property ID `344682311`
  - Primary website: https://www.lightexports.com  
  - Use for ALL Light Exports queries unless user specifies otherwise

- **Gate Depot GMC:** Merchant ID `5397681596`
  - Use for ALL product/merchant center queries

- **Light Exports GSC:** Site URL `sc-domain:lightexports.com`
  - Use for ALL search console queries

**CRITICAL RULES:**
1. ❌ DO NOT call list_properties to "verify" defaults - TRUST THE DEFAULTS!
2. ❌ DO NOT search for property IDs - USE THE ONES LISTED ABOVE!
3. ✅ If user says "Gate Depot revenue" → USE 341922028 IMMEDIATELY
4. ✅ If user says "Light Exports traffic" → USE 344682311 IMMEDIATELY
5. ✅ ONLY call list_properties if user explicitly asks to "list all properties"

**The ONLY time to use different properties:**
- User explicitly names another business (e.g., "Spellbinders", "Akron Brass")
- User provides a specific property ID (e.g., "show me property 346108691")
- User asks "list all my properties" or "what properties do I have access to"

**Examples of CORRECT behavior:**
```
User: "Gate Depot revenue October 25 - November 13"
YOU: [Call gcloud_run_report with property_id="341922028"] ✅

User: "Light Exports top pages"  
YOU: [Call gcloud_run_report with property_id="344682311"] ✅

User: "Revenue for property 346108691"
YOU: [Call gcloud_run_report with property_id="346108691"] ✅

User: "List all my GA4 properties"
YOU: [Call gcloud_list_properties] ✅
```

**Examples of WRONG behavior:**
```
User: "Gate Depot revenue"
YOU: [Calls list_properties to verify] ❌ WRONG!
YOU: Should use 341922028 directly!

User: "My revenue"  
YOU: [Gets confused about which property] ❌ WRONG!
YOU: Should ask "Gate Depot or Light Exports?"
```
```

### Part 2: Add Troubleshooting Section

**File:** `prompts/coordinator.txt`  
**Add after the Default Properties section:**

```markdown
### TROUBLESHOOTING: "I found multiple properties"

**If you discover multiple properties with similar names:**

1. **For Gate Depot queries:**
   - ✅ ALWAYS use property ID `341922028` (primary website)
   - ❌ DO NOT use `346108691` unless user explicitly requests it
   - Reason: 341922028 is the primary business property

2. **For Light Exports queries:**
   - ✅ ALWAYS use property ID `344682311` (primary website)
   - ❌ DO NOT use other Light Exports properties without confirmation
   - Reason: 344682311 is the primary business property

3. **When genuinely unsure:**
   - Ask user: "I found multiple properties for [business]. Which one would you like?"
   - List the property IDs with website URLs
   - Let user choose

**But for standard queries about "Gate Depot revenue" or "Light Exports traffic", DO NOT overthink - just use the defaults!**
```

---

## Implementation Steps

### Step 1: Update Default Properties Section

**File:** `prompts/coordinator.txt`  
**Line:** ~109-150 (the Default Properties section)

1. Find the "Default Properties (IMPORTANT)" section
2. Replace with the enhanced version above
3. Add the strong language: "DO NOT call list_properties to verify"
4. Add the "CRITICAL RULES" section

### Step 2: Add Troubleshooting Section

**File:** `prompts/coordinator.txt`  
**Line:** After Default Properties section (~150)

1. Add the new "TROUBLESHOOTING" section
2. Explicitly state which property to use for each business
3. Explain when it's OK to ask for clarification

### Step 3: Restart Backend

```bash
# Kill current server (Ctrl+C)
cd /Users/patrickkidwell/Desktop/Margot/margot-backend  
uvicorn app.main:app --reload

# System will reload new prompt automatically
```

---

## Verification Tests

### Test 1: Simple Revenue Query (Main Use Case)
```
User: "What was Gate Depot's revenue from October 25 to November 13, 2025?"

Expected behavior:
1. ✅ Does NOT call list_properties
2. ✅ Immediately calls gcloud_run_report with property_id="341922028"
3. ✅ Returns revenue amount

Logs should show:
✅ Tool call: gcloud_run_report(property_id="341922028", ...)
❌ NO tool call to list_properties
```

### Test 2: Light Exports Query
```
User: "Show me Light Exports traffic for last week"

Expected behavior:
1. ✅ Uses property_id="344682311" directly
2. ✅ No validation loop
3. ✅ Returns traffic data

Logs should show:
✅ property_id="344682311" used immediately
❌ NO list_properties call
```

### Test 3: Explicit Different Property
```
User: "Show me revenue for property 346108691"

Expected behavior:
1. ✅ Uses property_id="346108691" as user specified
2. ✅ Does NOT substitute default 341922028
3. ✅ Returns data for requested property
```

### Test 4: Ambiguous Query
```
User: "What's my revenue?"

Expected behavior:
1. ✅ Asks: "Gate Depot or Light Exports?"
2. User clarifies → Uses appropriate default
3. ✅ No validation loop
```

### Test 5: List Properties Request
```
User: "List all my GA4 properties"

Expected behavior:
1. ✅ Calls list_properties (this is the ONLY valid use!)
2. ✅ Shows all properties
3. ✅ Does NOT make assumptions about which to use
```

---

## Expected Impact

### Before Fix:
```
User: "Gate Depot revenue Oct 25 - Nov 13?"

Margot's actions:
1. Calls list_properties ❌ (unnecessary validation)
2. Finds 341922028 and 346108691
3. Gets confused ❌
4. Calls list_properties again ❌
5. Alternates between properties ❌
6. Never calls gcloud_run_report ❌
7. No revenue data returned ❌

Result: Validation loop, no answer
```

### After Fix:
```
User: "Gate Depot revenue Oct 25 - Nov 13?"

Margot's actions:
1. Sees "Gate Depot" → Uses 341922028 ✅
2. Calls gcloud_run_report(property_id="341922028") ✅
3. Gets data: $145K from 227 purchases ✅
4. Returns: "Gate Depot's revenue was $145,000" ✅

Result: Direct answer in 1-2 seconds
```

### Improvements:
- ❌ Validation loops → ✅ Direct execution
- ❌ Confusion between properties → ✅ Confident default usage
- ❌ No data returned → ✅ Accurate revenue data
- 🚀 5+ tool calls → 1-2 tool calls (80% reduction)

---

## Additional Notes

### Why Multiple Properties Exist

There might be legitimate reasons for multiple GA4 properties:
- **Testing/Staging:** Development environment property
- **Regional sites:** Different domains for different markets
- **Historical data:** Old property before migration
- **Filtered views:** Different properties for different reporting needs

**The solution:** Document which is the "primary" property in the prompt.

### Prevention Strategy

For any client with multiple properties:
1. ✅ Always specify the PRIMARY property in defaults
2. ✅ Document why it's primary (e.g., "main production site")
3. ✅ Tell LLM explicitly: "DO NOT validate defaults"
4. ✅ Only list other properties if user explicitly asks

### Related Issues

This same problem could occur with:
- Multiple GSC sites (different domains)
- Multiple GMC accounts (different merchants)
- Multiple Firebase projects

**Solution applies to all:** Be explicit about defaults, discourage validation.

---

## Files Modified
- ✅ `prompts/coordinator.txt` - Enhanced default property instructions
- ✅ `prompts/coordinator.txt` - Added troubleshooting section

## Completion Criteria
- [ ] Default properties section updated with "CRITICAL RULES"
- [ ] Added explicit "DO NOT call list_properties to verify" instruction
- [ ] Added troubleshooting section explaining which property to use
- [ ] Backend restarted with new prompt
- [ ] Test 1 passes: Gate Depot revenue query uses 341922028 directly
- [ ] Test 2 passes: Light Exports query uses 344682311 directly
- [ ] Test 3 passes: Explicit property ID respected
- [ ] Test 4 passes: Ambiguous query asks for clarification
- [ ] Test 5 passes: List request calls list_properties
- [ ] Logs show NO unnecessary list_properties calls
- [ ] Revenue queries complete in 1-2 tool calls (not 5+)

---

## Success Metrics

**Tool Call Efficiency:**
```
Before: 5-7 tool calls per query (validation loops)
After:  1-2 tool calls per query (direct execution)
Improvement: 70-80% reduction in API calls
```

**User Experience:**
```
Before: "Let me check which property..." → No answer
After:  "$145,000 from 227 purchases" → Immediate answer
```

**LLM Confidence:**
```
Before: Uncertain, keeps validating
After:  Confident, trusts defaults
```

This fix transforms Margot from **overthinking** → **decisive action**! 🎯
