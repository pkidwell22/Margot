# Backend-018: Optimize Firecrawl Search for Better Results

**Priority:** HIGH  
**Estimated Time:** 30-45 minutes  
**Status:** Ready for Implementation  
**Complexity:** LOW - Simple parameter additions

---

## 🎯 Objective

Improve Firecrawl search quality by using its built-in features correctly:
1. **Time filtering** (`tbs` parameter) for temporal queries
2. **News sources** for current events
3. **Stay within 20k free credits** (no scraping needed)

This fixes the "ESPN homepage" problem where we get generic snippets instead of actual content.

---

## 🚨 Current Problem

**What's happening now:**
```python
firecrawl.search("NFL game last night final score", limit=5)
```

**Returns:**
```json
{
  "title": "NFL on ESPN - Scores, Stats and Highlights",
  "description": "Visit ESPN for NFL live scores...",  // Generic homepage text
  "url": "https://www.espn.com/nfl/"
}
```

**Why it's bad:**
- ❌ Returns generic homepage descriptions
- ❌ No actual game scores or content
- ❌ Model can't answer the question
- ❌ Not using Firecrawl's filtering features

---

## ✅ Solution

Use Firecrawl's built-in filtering:

### Feature 1: Time-Based Search (`tbs` parameter)

Filter to only recent results:

```python
# Past 24 hours only
results = firecrawl.search(
    "NFL game last night final score",
    limit=5,
    tbs="qdr:d"  # d = day
)
```

**Common time filters:**
- `"qdr:h"` - Past hour
- `"qdr:d"` - Past 24 hours  
- `"qdr:w"` - Past week
- `"qdr:m"` - Past month

### Feature 2: News Sources

For current events, use news-specific search:

```python
results = firecrawl.search(
    "NFL game last night",
    sources=["news"],  # News only, not web
    limit=5
)
```

Returns news articles instead of generic homepages.

---

## 📋 Implementation

### File: `/app/services/firecrawl_service.py`

**Step 1: Add Helper to Detect Query Type (Top of File)**

```python
def classify_search_query(query: str) -> dict:
    """
    Classify query to determine best search parameters.
    
    Returns:
        dict with:
        - use_news: bool (should use news source)
        - time_filter: str or None (tbs parameter)
    """
    query_lower = query.lower()
    
    # Temporal indicators
    temporal_patterns = {
        "last night": "qdr:d",
        "yesterday": "qdr:d",
        "today": "qdr:d",
        "this morning": "qdr:d",
        "recent": "qdr:w",
        "latest": "qdr:w",
        "this week": "qdr:w",
        "current": "qdr:d",
    }
    
    # Check for temporal patterns
    time_filter = None
    for pattern, tbs_value in temporal_patterns.items():
        if pattern in query_lower:
            time_filter = tbs_value
            break
    
    # Use news source for current events
    news_indicators = [
        "last night", "yesterday", "today", "latest", "recent",
        "who won", "what happened", "breaking", "news about"
    ]
    use_news = any(indicator in query_lower for indicator in news_indicators)
    
    return {
        "use_news": use_news,
        "time_filter": time_filter
    }
```

**Step 2: Update search_web() Function**

Replace your current `search_web()` implementation with:

```python
async def search_web(query: str, num_results: int = 5) -> Dict:
    """
    Search the web using Firecrawl with intelligent parameter selection.
    
    Args:
        query: Search query
        num_results: Number of results (default 5)
    
    Returns:
        Dict with search results and metadata
    """
    logger.info(f"[WEB] Firecrawl search: {query} (limit: {num_results})")
    
    # Classify query to determine best parameters
    query_type = classify_search_query(query)
    
    # Build search parameters
    search_params = {
        "query": query,
        "limit": num_results
    }
    
    # Add news source for current events
    if query_type["use_news"]:
        search_params["sources"] = ["news"]
        logger.info(f"[WEB] Using news source for current event query")
    
    # Add time filter for temporal queries
    if query_type["time_filter"]:
        search_params["tbs"] = query_type["time_filter"]
        logger.info(f"[WEB] Time filter: {query_type['time_filter']}")
    
    try:
        # Make the API call
        response = await httpx_client.post(
            f"{FIRECRAWL_BASE_URL}/search",
            json=search_params,
            headers={"Authorization": f"Bearer {FIRECRAWL_API_KEY}"},
            timeout=30.0
        )
        
        response.raise_for_status()
        data = response.json()
        
        if not data.get("success"):
            logger.error(f"[WEB] Firecrawl search failed: {data}")
            return {"results": [], "error": "Search failed"}
        
        # Extract results
        results = []
        web_results = data.get("data", {}).get("web", [])
        news_results = data.get("data", {}).get("news", [])
        
        # Combine web and news results
        all_results = web_results + news_results
        
        for item in all_results[:num_results]:
            result = {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": item.get("description", "") or item.get("snippet", ""),
                "source": urlparse(item.get("url", "")).netloc.replace("www.", ""),
            }
            
            # Add publish date if available (from news results)
            if "date" in item:
                result["publishedDate"] = item["date"]
            
            results.append(result)
        
        logger.info(f"[WEB] Search successful: {len(results)} results")
        
        return {
            "results": results,
            "query": query,
            "query_type": query_type,
            "total_results": len(results)
        }
        
    except httpx.HTTPError as e:
        logger.error(f"[WEB] Firecrawl API error: {e}")
        return {"results": [], "error": str(e)}
    except Exception as e:
        logger.error(f"[WEB] Unexpected error: {e}")
        return {"results": [], "error": str(e)}
```

---

## 🧪 Testing

### Test Case 1: Temporal Query with Time Filter

**Input:**
```python
search_web("Who won the NFL game last night?")
```

**Expected:**
- `sources: ["news"]` ✓
- `tbs: "qdr:d"` ✓
- Returns news articles from past 24 hours
- Actual game scores, not ESPN homepage

**Logs should show:**
```
[WEB] Firecrawl search: Who won the NFL game last night? (limit: 5)
[WEB] Using news source for current event query
[WEB] Time filter: qdr:d
[WEB] Search successful: 5 results
```

### Test Case 2: Recent News Query

**Input:**
```python
search_web("Latest AI news")
```

**Expected:**
- `sources: ["news"]` ✓
- `tbs: "qdr:w"` ✓
- Returns recent news articles

### Test Case 3: General Knowledge (No Filters)

**Input:**
```python
search_web("How does photosynthesis work?")
```

**Expected:**
- No `sources` parameter (regular web search)
- No `tbs` parameter
- Returns educational content

### Test Case 4: Historical Query (No Time Filter)

**Input:**
```python
search_web("Who won Super Bowl 2020?")
```

**Expected:**
- No `sources` parameter
- No `tbs` parameter
- Returns historical information

---

## 📊 Expected Results

### Before This Change:
```
Query: "Who won the NFL game last night?"

Results:
- ESPN Homepage (generic description)
- NFL.com Homepage (generic description)
- Yahoo Sports Homepage (generic description)

Model response: "I can't see which specific matchup..."
```

### After This Change:
```
Query: "Who won the NFL game last night?"

Results (with sources=["news"], tbs="qdr:d"):
- "Eagles defeat Packers 27-20 in Monday Night Football"
- "Chiefs rally past Broncos 24-17"
- "Bills cruise past Dolphins 31-10"

Model response: "The Eagles won 27-20 against the Packers..."
```

---

## 💰 Cost Analysis

**Current usage:**
- Basic search: ~1 credit per search (2 credits per 10 results)
- 20,000 credits = ~200,000 searches

**After this change:**
- Same cost (no scraping, just better parameters)
- Still ~200,000 searches available
- No additional credit usage

**This is pure quality improvement with zero cost increase.**

---

## 🎯 Success Metrics

After implementation:

- [ ] Temporal queries return recent articles (not homepages)
- [ ] Model can extract specific data from results
- [ ] "I can't see which matchup" errors eliminated
- [ ] Logs show appropriate source/time filter usage
- [ ] All test cases pass
- [ ] No increase in credit usage

---

## 🔄 Migration Notes

**Backward Compatibility:** ✅ Yes
- Existing code continues to work
- Only adding parameters, not removing functionality
- No breaking changes

**Rollback Plan:**
- If issues arise, simply remove the `classify_search_query()` logic
- Fall back to basic search without parameters

---

## 📚 References

- Firecrawl Search Docs: https://docs.firecrawl.dev/features/search
- Time-based search (`tbs`): See uploaded docs
- News sources: See uploaded docs
- Your 20k free credits remain intact

---

## 🚀 Implementation Checklist

- [ ] Add `classify_search_query()` helper function
- [ ] Update `search_web()` with intelligent parameters
- [ ] Test temporal query ("Who won last night?")
- [ ] Test recent news query ("Latest AI news")
- [ ] Test general knowledge (no filters)
- [ ] Test historical query (no time filter)
- [ ] Verify logs show correct parameters
- [ ] Confirm model can answer temporal questions
- [ ] Deploy to production

**Estimated time:** 30-45 minutes

This is a simple, high-impact change that makes your search actually work properly using Firecrawl's built-in features.
