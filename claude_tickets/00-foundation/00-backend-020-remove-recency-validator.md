# Backend-020: Remove RecencyValidator

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 15 minutes  
**Dependencies**: Backend-019 (completed)

## Context

RecencyValidator was built to filter out "stale" search results from Firecrawl, but it's now causing more harm than good:

1. **Filtering good results**: Removes Yahoo Sports, CBS Sports - excellent sources for sports scores
2. **Unnecessary complexity**: 200+ lines of code maintaining hardcoded domain lists
3. **Original problem doesn't exist**: The "generic ESPN homepage" issue was caused by invalid `tbs`/`sources` parameters (fixed in Backend-019)
4. **Firecrawl does this already**: Firecrawl's ranking naturally prioritizes recent, relevant content

**Proof it's unnecessary**: The curl test in Backend-019 showed Firecrawl returning perfect results:
```json
{
  "title": "Eagles-Packers on 'Monday Night Football': What We Learned from Philadelphia's 10-7 win"
}
```

That's exactly what we want - no filtering needed!

## What to Change

### 1. Remove RecencyValidator Calls from `/app/services/chat.py`

**Current code (~line 145-150)**:
```python
# Validate recency for temporal queries
if should_search:
    validated_results = recency_validator.validate_results(
        search_results, query
    )
    formatted_results = format_search_results(validated_results)
```

**New code**:
```python
# Use search results directly - Firecrawl returns good results by default
if should_search:
    formatted_results = format_search_results(search_results)
```

### 2. Delete RecencyValidator Files

Remove these files entirely:
- `/app/utils/recency_validator.py`
- `/app/utils/temporal_detector.py` (if it's only used by RecencyValidator)

### 3. Remove Imports

In `/app/services/chat.py`, remove:
```python
from app.utils.recency_validator import RecencyValidator
```

And remove the initialization:
```python
recency_validator = RecencyValidator()
```

## Testing

### Test Case 1: Temporal Query
```bash
Query: "Who won Monday Night Football last night?"

Expected behavior:
- ✅ Meta-router detects temporal pattern
- ✅ Calls search_web with tool_choice="required"
- ✅ Firecrawl returns ESPN, Yahoo Sports, CBS Sports, NFL.com
- ✅ All results passed directly to LLM (no filtering)
- ✅ Margot responds: "The Eagles beat the Packers 10-7"
```

### Test Case 2: Non-Temporal Query
```bash
Query: "What is the capital of France?"

Expected behavior:
- ✅ Meta-router detects general knowledge (confidence < 0.7)
- ✅ No search triggered
- ✅ Margot responds directly: "The capital of France is Paris"
```

### Test Case 3: Market Query
```bash
Query: "What's the current Bitcoin price?"

Expected behavior:
- ✅ Meta-router detects market query
- ✅ Calls search_web with tool_choice="required"
- ✅ Firecrawl returns CoinMarketCap, CoinDesk, etc.
- ✅ All results passed to LLM
- ✅ Margot responds with current price
```

## Success Criteria

- ✅ RecencyValidator completely removed from codebase
- ✅ Search results passed directly from Firecrawl to LLM
- ✅ No 500 errors (fixed in Backend-019)
- ✅ No filtering of Yahoo/CBS Sports results
- ✅ Margot successfully answers temporal queries
- ✅ Backend logs show: "Search successful: N results" (no validation step)

## Notes

- The query classification logic in `MetaRouter` stays - it's still valuable for deciding when to search
- The temporal detection patterns stay - they determine `tool_choice="required"`
- We're only removing the post-search filtering that was blocking good results
- This simplifies the codebase and improves result quality simultaneously

## Log Output to Expect

**Before (with RecencyValidator)**:
```
[WEB] Search successful: 5 results (avg confidence: 0.77)
[WEB] Filtering results for temporal query...
[WEB] KEPT: https://www.espn.com/nfl/ (trusted: ESPN)
[WEB] KEPT: https://www.nfl.com/news/ (trusted: NFL.com)
[WEB] FILTERED: https://sports.yahoo.com/ (no date + temporal query)
[WEB] FILTERED: https://www.cbssports.com/ (no date + temporal query)
[WEB] Filtered from 5 to 2 results
```

**After (no filtering)**:
```
[WEB] Search successful: 5 results
[WEB] Passing all results to LLM
```

Much simpler, much better!
