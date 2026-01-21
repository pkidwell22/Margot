# LR-016: Increase Source Volume and Extraction Depth

## Overview

Increase the number of sources scraped and facts extracted per subtopic to provide richer material for synthesis. Currently the system gathers ~12 sources per research (4 subtopics × 3 scraped URLs). This ticket increases that to ~20-24 sources while maintaining reasonable execution time.

## Current Configuration

```python
# orchestrator_v2.py - LightResearchConfig
search_results_per_subtopic: int = 5      # URLs returned from search
max_urls_to_scrape: int = 3               # URLs actually scraped
max_content_length: int = 8000            # Chars per scraped page
max_facts_per_subtopic: int = 8           # Facts extracted
max_concurrent_researchers: int = 4       # Parallel subtopic workers
```

## Proposed Configuration

```python
# orchestrator_v2.py - LightResearchConfig  
search_results_per_subtopic: int = 8      # +3: More URL candidates
max_urls_to_scrape: int = 5               # +2: More content to compress
max_content_length: int = 12000           # +4K: More context per page
max_facts_per_subtopic: int = 12          # +4: Richer fact extraction
max_concurrent_researchers: int = 4       # Unchanged (resource limit)
```

## Expected Impact

| Metric | Before | After | Change |
|--------|--------|-------|--------|
| Sources per research | ~12 | ~20 | +67% |
| Facts per research | ~32 | ~48 | +50% |
| Execution time | ~45s | ~60-75s | +33-67% |
| Cost per research | ~$0.01 | ~$0.015 | +50% |

## Implementation

### File: `margot-backend/app/services/light_research/orchestrator_v2.py`

```python
@dataclass
class LightResearchConfig:
    planner_model: str = "x-ai/grok-4.1-fast"
    researcher_model: str = "x-ai/grok-4.1-fast"
    compressor_model: str = "openai/gpt-4o-mini"
    synthesis_model: str = "x-ai/grok-4.1-fast"
    max_subtopics: int = 4
    min_subtopics: int = 2
    # UPDATED VALUES:
    search_results_per_subtopic: int = 8   # Was 5
    max_urls_to_scrape: int = 5            # Was 3
    max_content_length: int = 12000        # Was 8000
    max_facts_per_subtopic: int = 12       # Was 8
    max_concurrent_researchers: int = 4
    max_key_findings: int = 7
    max_sections: int = 5
    search_timeout: float = 30.0
    scrape_timeout: float = 30.0
```

### File: `margot-backend/app/services/light_research/research_agents_v2.py`

Update the COMPRESS_PROMPT to handle larger content:

```python
COMPRESS_PROMPT = """Extract key facts from this content about "{title}".

Rules:
- Bullet points only, no prose
- Include specific numbers, dates, names, quotes
- Skip boilerplate, navigation, ads
- Max 50 bullet points (increased from 30)
- Prioritize unique, specific information

Content:
{content}"""
```

Update the scraping loop to handle more URLs:

```python
# In research_subtopic method - increase content truncation
for i, url in enumerate(urls[:self.config.max_urls_to_scrape]):
    try:
        r = await asyncio.wait_for(
            self.firecrawl.scrape_url(url), 
            timeout=self.config.scrape_timeout
        )
        if r.get("success") and r.get("markdown"):
            # Increased from 2000 to 3000 chars per source for snippet
            scraped.append(f"[{i+1}] {r.get('title', url)}\n{r['markdown'][:3000]}")
            if i < len(sources): 
                sources[i].content = r['markdown'][:self.config.max_content_length]
    except: 
        pass
```

## Testing

1. **Execution Time Test**
   ```bash
   # Run 3 research queries and measure timing
   curl -X POST http://localhost:8000/api/chat/completions \
     -H "Content-Type: application/json" \
     -d '{"messages":[{"role":"user","content":"What are the latest developments in quantum computing?"}],"use_light_research":true}'
   ```
   Expected: 60-75 seconds (acceptable increase)

2. **Source Count Verification**
   - Check `sources_found` in research_progress events
   - Verify final report has 18-24 citations

3. **Quality Check**
   - Compare report depth between old and new config
   - Sections should have more substantive content

## Rollback

Revert config values to original:
```python
search_results_per_subtopic: int = 5
max_urls_to_scrape: int = 3
max_content_length: int = 8000
max_facts_per_subtopic: int = 8
```

## Acceptance Criteria

- [ ] Config values updated in orchestrator_v2.py
- [ ] COMPRESS_PROMPT updated to handle 50 bullet points
- [ ] Scraping snippet increased to 3000 chars
- [ ] Test query completes in <90 seconds
- [ ] Final report contains 18+ sources
- [ ] No increase in error rate

## Estimated Time

1 hour

## Priority

High - Quick win with immediate quality improvement
