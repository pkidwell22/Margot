# Ticket 04: Implement Dual-Channel Retrieval

## Objective
Build dual-channel evidence gathering: Web Search (Firecrawl) + Technical Corpus (GitHub MCP, Google Cloud MCP).

## Context
- Uses research plans from Ticket 03
- Implements both breadth (web) and depth (technical docs/repos)
- Returns scored evidence for analysis

## Implementation Checklist

### File: `backend/app/services/research/dual_retrieval.py`

**Core Components**:
- [ ] `WebSearchLayer` - Firecrawl integration for web results
- [ ] `TechnicalCorpusLayer` - GitHub MCP + Google Cloud MCP search
- [ ] `DualChannelRetriever` - orchestrates both channels
- [ ] Evidence normalization (common format from different sources)
- [ ] Deduplication across channels

**WebSearchLayer**:
```python
class WebSearchLayer:
    async def search(
        self, 
        keywords: List[str],
        max_results: int = 20
    ) -> List[ResearchEvidence]:
        # Use Firecrawl MCP to search web
        # Normalize results to ResearchEvidence format
```

**TechnicalCorpusLayer**:
```python
class TechnicalCorpusLayer:
    async def search_repositories(
        self,
        keywords: List[str]
    ) -> List[ResearchEvidence]:
        # Use GitHub MCP to search code/repos
        
    async def search_documentation(
        self,
        keywords: List[str]  
    ) -> List[ResearchEvidence]:
        # Search documentation (if available)
```

**DualChannelRetriever**:
```python
class DualChannelRetriever:
    async def gather_evidence(
        self,
        research_plan: ResearchPlan
    ) -> List[ResearchEvidence]:
        # Run both channels in parallel
        web_results = await self.web_layer.search(
            research_plan.keyword_expansions
        )
        corpus_results = await self.corpus_layer.search(
            research_plan.keyword_expansions
        )
        
        # Deduplicate and return
        return self._deduplicate(web_results + corpus_results)
```

## Integration with Research Agent

**Update `deep_research_agent.py`**:
```python
from .dual_retrieval import DualChannelRetriever

class DeepResearchAgent:
    def __init__(self):
        # ... existing
        self.retriever = DualChannelRetriever()
    
    # Replace _gather_evidence_placeholder with:
    async def _gather_evidence(
        self,
        research_plan: ResearchPlan
    ) -> List[ResearchEvidence]:
        return await self.retriever.gather_evidence(research_plan)
```

## Testing

**Test Cases**:
- [ ] Firecrawl returns web results
- [ ] GitHub MCP returns repository results
- [ ] Deduplication removes duplicate URLs
- [ ] Evidence has correct metadata (source_type, timestamp, URL)
- [ ] Both channels run in parallel (performance test)

## Success Criteria
1. ✅ Web search returns 10-20 relevant results
2. ✅ Technical corpus search returns GitHub/docs results  
3. ✅ Results are deduplicated
4. ✅ Evidence tagged with source type and timestamp
5. ✅ Runs in <5 seconds for typical query

## Cost Impact
- Firecrawl: $0.002-0.005 per search
- GitHub MCP: Free (rate-limited)
- **Total per research**: ~$0.01-0.02 for retrieval

## Next: Ticket 05 - Pattern Detection
