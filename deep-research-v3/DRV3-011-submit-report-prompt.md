# DRV3-011: Fix submit_report Prompt Instructions

## Priority: P1 (Root Cause Fix)

## Problem Statement

The Deep Research V3 agent prompt (`deep_research_agent.txt`) does NOT instruct the model to use the `submit_report` function. While the tool is correctly added to the available tools list (in `get_available_tools()`), the prompt explicitly tells the agent to "Output the complete markdown report" which causes the model to generate raw markdown instead of calling the function.

**Evidence from logs:**
```
[AGENT-1] Using fallback report generation (submit_report not called)
[AGENT-2] Using fallback report generation (submit_report not called)
[AGENT-3] Using fallback report generation (submit_report not called)
[AGENT-4] Using fallback report generation (submit_report not called)
```

## Root Cause Analysis

1. **Prompt File**: `margot-backend/prompts/deep_research_agent.txt`
   - Line ~300: "Output the complete markdown report now" tells model to output text
   - Never mentions `submit_report` function anywhere
   
2. **Report Generation Prompt** (in `_generate_report` method, line ~1577):
   ```python
   report_prompt = """Now produce your final research report...
   ...
   Output the complete markdown report now."""
   ```
   This explicitly tells the model to output markdown instead of calling `submit_report`.

3. **The tool IS available** but the model doesn't know to use it because:
   - The prompt says "output markdown" not "call submit_report"
   - Grok follows instructions literally

## Solution

### Phase 1: Update System Prompt

Modify `deep_research_agent.txt` to instruct using `submit_report`:

**Add new section after "## Report Format":**

```markdown
## Submitting Your Report

When your research is complete and you have gathered sufficient findings:

1. **DO NOT output the report as raw markdown**
2. **Call the `submit_report` function** with your structured findings

The `submit_report` function accepts these parameters:
- `executive_summary` (string): 2-3 sentence summary of key findings
- `findings` (array): List of findings, each with:
  - `claim`: The key finding as a declarative statement
  - `evidence`: Specific data, quotes, or facts supporting the claim
  - `confidence`: "high", "medium", or "low"
  - `source_ids`: Array of source IDs (e.g., [1, 3, 5])
  - `implications`: What this finding means for the broader question
- `contradictions` (array): Points where sources disagree
- `information_gaps` (array): What couldn't be determined
- `novel_insights` (array): Your analytical contributions

**Example:**
```json
{
  "executive_summary": "AI chip demand has doubled in 2024...",
  "findings": [
    {
      "claim": "NVIDIA controls 80% of AI training chip market",
      "evidence": "Mercury Research Q3 2024 data shows...",
      "confidence": "high",
      "source_ids": [1, 4],
      "implications": "Creates supply chain dependency..."
    }
  ],
  "contradictions": ["Sources disagree on AMD market share..."],
  "information_gaps": ["No data available for China market..."],
  "novel_insights": ["Combined with recent export controls..."]
}
```

IMPORTANT: Call `submit_report` instead of writing the report as text.
```

### Phase 2: Update Report Generation Prompt

In `researcher_agent.py`, modify the `_generate_report` method's prompt (line ~1577):

**Before:**
```python
report_prompt = """Now produce your final research report following the exact format specified in your system prompt.
...
Output the complete markdown report now."""
```

**After:**
```python
report_prompt = """Your research is complete. Now submit your findings.

IMPORTANT: Do NOT output the report as text. Instead, call the `submit_report` function with your structured findings.

The submit_report function parameters:
- executive_summary: 2-3 sentence summary
- findings: Array of {claim, evidence, confidence, source_ids, implications}
- contradictions: Array of strings
- information_gaps: Array of strings  
- novel_insights: Array of strings

Call submit_report now with your research findings."""
```

### Phase 3: Enforce Function Call

Add explicit tool_choice to force function call when generating report:

```python
# In _generate_report, when we know the model should submit
response = await self.llm_service.get_completion(
    messages=messages,
    model=self.config.model,
    temperature=0.3,
    tools=tools,
    tool_choice={"type": "function", "function": {"name": "submit_report"}},  # Force it
    max_tokens=8192,
)
```

## Implementation

### Files to Modify

1. `margot-backend/prompts/deep_research_agent.txt`
   - Add "Submitting Your Report" section
   - Remove "Output the complete markdown report" instruction

2. `margot-backend/app/services/deep_research_v2/researcher_agent.py`
   - Update `_generate_report` prompt (~line 1577)
   - Add `tool_choice` to force `submit_report` call

### Testing

1. Run deep research with verbose logging
2. Verify logs show: `"Using structured report from submit_report"`
3. Verify NO logs show: `"Using fallback report generation"`
4. Check that reports are NOT duplicated

## Acceptance Criteria

- [ ] All 4 agents call `submit_report` function (no fallback)
- [ ] Logs show "Using structured report from submit_report"
- [ ] No duplicate report generation
- [ ] Report validation passes on first attempt

## Effort Estimate

- **Implementation**: 30 minutes
- **Testing**: 30 minutes
- **Total**: 1 hour

## Rollback Plan

If issues occur:
1. Revert prompt changes
2. Fallback path still works (just with duplicates)
3. DRV3-011a can keep enhanced dedup as safety net

---

**Note**: This is the ROOT CAUSE fix. DRV3-011a (enhanced deduplication) is a defensive measure that should be implemented alongside this fix to handle edge cases where models still don't call the function.
