# LR-002: Fix Firecrawl Methods in research_agents.py

## Problem
V2 uses wrong Firecrawl method signatures that don't match production.

## Fix 1: Search Method (line ~305)

### Current
```python
result = await self.firecrawl.search(
    query=search_query,
    limit=5
)
urls = [r.get("url") for r in result.get("results", []) if r.get("url")]
```

### Required
```python
result = await self.firecrawl.search_web(
    query=search_query,
    num_results=5
)
if result.get("success"):
    urls = [r.get("url") for r in result.get("results", []) if r.get("url")]
else:
    urls = []
```

## Fix 2: Scrape Method (line ~346)

### Current
```python
result = await self.firecrawl.scrape(
    url=url,
    formats=["markdown"]
)

if result.get("success") and result.get("markdown"):
    ...
```

### Required
```python
result = await self.firecrawl.scrape_url(url)

if result.get("success") and result.get("markdown"):
    return {
        "markdown": result["markdown"],
        "title": result.get("title", url),
        "domain": domain,
        "author": None,  # Not returned by scrape_url
        "published_date": None
    }
```

## Fix 3: Model Names (lines ~41-43)

### Current
```python
planner_model: str = "x-ai/grok-3-fast"
researcher_model: str = "x-ai/grok-3-fast"
```

### Required
```python
planner_model: str = "x-ai/grok-4.1-fast"
researcher_model: str = "x-ai/grok-4.1-fast"
```

## Test
```python
# Should call search_web not search
result = await firecrawl.search_web("AI agents", num_results=5)
assert "results" in result

# Should call scrape_url not scrape
result = await firecrawl.scrape_url("https://example.com")
assert "markdown" in result
```
