# DRV3-008: Source Following (Fetch Referenced Documents)

## Priority: P2
## Estimated Time: 3-4 hours
## Dependencies: DRV3-002 (Source Capture)

---

## Problem Statement

When agents find search results that reference primary sources, they don't follow the trail:

```
Search result: "According to a 2024 MIT study on quantum computing..."
Agent: Uses the search result snippet, doesn't fetch the MIT study
```

Real research requires **following the source chain**:
1. Search result mentions a study → fetch the study
2. Study cites methodology from another paper → consider fetching that too
3. News article quotes an official report → get the original report

This is what separates research from search aggregation.

---

## Solution

Add source following capability:
1. Detect references to primary sources in search results
2. Automatically queue high-value references for fetching
3. Limit depth and count to prevent runaway fetching
4. Track provenance (where each source was discovered)

---

## Implementation Steps

### 1. Add reference detection to worker compression

**File:** `worker_service.py`

Update compression prompt to extract references:

```python
def _build_web_compression_prompt(self, url, title, content, query_context, source_type):
    # ... existing prompt structure
    
    return f"""You are a research compression worker. Extract key information from this {source_guidance['source_name']}.

RESEARCH CONTEXT: {query_context}

SOURCE URL: {url}
SOURCE TITLE: {title}

RAW CONTENT:
{content}

---

Extract and return ONLY a JSON object:
{{
  "title": "Page title",
  "url": "{url}",
  "date": "Publication date if found, else null",
  "source_tier": "tier_1|tier_2|tier_3|tier_4",
  "credibility_notes": "Brief assessment",
  "stance": "Source's position",
  "key_claims": ["claim 1", "claim 2"],
  "entities": ["entity 1", "entity 2"],
  "relevance_score": 0.0-1.0,
  
  "referenced_sources": [
    {{
      "type": "study|report|documentation|news|data",
      "title": "Title if mentioned",
      "url": "URL if explicitly provided, else null",
      "description": "What this reference is",
      "priority": "high|medium|low"
    }}
  ]
}}

For referenced_sources, extract mentions of:
- Academic studies or papers (priority: high if peer-reviewed)
- Official reports or documentation (priority: high)
- Government data or statistics (priority: high)
- Expert blog posts or articles (priority: medium)
- News articles (priority: medium)
- Only include if URL is explicit OR title is specific enough to search

CRITICAL: Output ONLY valid JSON."""
```

### 2. Update CompressedSource model

**File:** `worker_service.py`

```python
@dataclass
class ReferencedSource:
    """A source referenced within content."""
    type: str  # study, report, documentation, news, data
    title: Optional[str] = None
    url: Optional[str] = None
    description: str = ""
    priority: str = "medium"  # high, medium, low


@dataclass
class CompressedSource:
    """Structured output from web page compression."""
    title: str
    url: str
    date: Optional[str]
    source_tier: str
    credibility_notes: str
    stance: str
    key_claims: List[str]
    entities: List[str]
    relevance_score: float
    
    # NEW: References found in this source
    referenced_sources: List[ReferencedSource] = field(default_factory=list)
    
    # NEW: Provenance tracking
    is_followed_reference: bool = False
    discovered_in: Optional[str] = None  # URL where this was referenced
```

### 3. Add source following logic to researcher agent

**File:** `researcher_agent.py`

```python
class ResearcherAgent:
    def __init__(self, ...):
        # ... existing init
        
        # Source following configuration
        self._followed_urls: Set[str] = set()
        self._max_follows_per_search = 2  # Max references to follow per search
        self._max_total_follows = 5  # Max total follows per research session
        self._total_follows = 0
    
    async def _follow_high_priority_references(
        self,
        compressed_results: List[CompressedSource],
        original_query: str,
    ) -> List[CompressedSource]:
        """
        Follow high-priority references found in search results.
        
        Args:
            compressed_results: Results from search with extracted references
            original_query: The search query (for context in compression)
            
        Returns:
            Additional compressed sources from followed references
        """
        if self._total_follows >= self._max_total_follows:
            logger.debug(f"[AGENT-{self.agent_id}] Max follows reached, skipping")
            return []
        
        additional_sources = []
        follows_this_search = 0
        
        for result in compressed_results:
            if not hasattr(result, 'referenced_sources') or not result.referenced_sources:
                continue
            
            # Get high-priority references with URLs
            high_priority = [
                ref for ref in result.referenced_sources
                if ref.priority == "high" 
                and ref.url 
                and ref.url not in self._followed_urls
                and self._is_fetchable_url(ref.url)
            ]
            
            for ref in high_priority:
                # Check limits
                if follows_this_search >= self._max_follows_per_search:
                    break
                if self._total_follows >= self._max_total_follows:
                    break
                
                logger.info(
                    f"[AGENT-{self.agent_id}] Following reference: "
                    f"{ref.title or 'Untitled'} ({ref.type}) from {result.url[:50]}..."
                )
                
                try:
                    # Fetch the referenced source
                    fetched_content = await execute_tool(
                        tool_name="web_fetch",
                        arguments={"url": ref.url},
                        user_id=self.user_id,
                    )
                    
                    if fetched_content:
                        # Compress the fetched content
                        if self.worker:
                            compressed = await self.worker.compress_web_result(
                                url=ref.url,
                                title=ref.title or "",
                                content=fetched_content.get("content", fetched_content.get("markdown", "")),
                                query_context=f"{self.angle.title}: {original_query}",
                                source_type="web_fetch",
                            )
                            
                            # Mark provenance
                            compressed.is_followed_reference = True
                            compressed.discovered_in = result.url
                            
                            additional_sources.append(compressed)
                        
                        # Track
                        self._followed_urls.add(ref.url)
                        self._total_follows += 1
                        follows_this_search += 1
                        
                        # Register in source registry
                        if self.source_registry:
                            source_id = self.source_registry.register_from_compressed(
                                compressed=compressed,
                                tool_name="web_fetch",
                                query=f"[followed from {result.url[:30]}...]",
                            )
                        
                        # Emit event
                        if self.emit_event:
                            await self.emit_event({
                                "type": "deep_v2_source_followed",
                                "agent_id": self.agent_id,
                                "source_url": ref.url,
                                "source_type": ref.type,
                                "source_title": ref.title,
                                "discovered_in": result.url,
                                "total_follows": self._total_follows,
                            })
                
                except Exception as e:
                    logger.warning(
                        f"[AGENT-{self.agent_id}] Failed to follow reference {ref.url}: {e}"
                    )
        
        if additional_sources:
            logger.info(
                f"[AGENT-{self.agent_id}] Followed {len(additional_sources)} references "
                f"(total: {self._total_follows}/{self._max_total_follows})"
            )
        
        return additional_sources
    
    def _is_fetchable_url(self, url: str) -> bool:
        """Check if URL is worth fetching."""
        if not url:
            return False
        
        url_lower = url.lower()
        
        # Must be HTTP(S)
        if not url_lower.startswith(("http://", "https://")):
            return False
        
        # Skip domains that require auth or have limited content
        skip_domains = [
            "twitter.com", "x.com",
            "facebook.com", "fb.com",
            "linkedin.com",
            "instagram.com",
            "youtube.com", "youtu.be",
            "tiktok.com",
            "reddit.com",  # Often requires auth for full content
        ]
        
        if any(domain in url_lower for domain in skip_domains):
            return False
        
        # Prefer certain high-value domains
        high_value_indicators = [
            ".gov", ".edu", "arxiv.org", "nature.com", 
            "sciencedirect.com", "springer.com", "ieee.org",
            "acm.org", "pubmed", "ncbi.nlm.nih.gov",
        ]
        
        # If high-value, definitely fetch
        if any(indicator in url_lower for indicator in high_value_indicators):
            return True
        
        # Skip file downloads (usually require special handling)
        skip_extensions = [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".zip"]
        if any(url_lower.endswith(ext) for ext in skip_extensions):
            # Could fetch PDFs with special handling in future
            return False
        
        return True
```

### 4. Integrate into execute_tool flow

**File:** `researcher_agent.py`

```python
async def execute_tool(self, tool_name: str, arguments: dict) -> Any:
    # ... existing tool execution code
    
    if tool_name == "web_search":
        query = arguments.get("query", "")
        
        # Execute search
        result = await execute_tool(...)
        
        # Compress results
        if self.worker and result:
            compressed = await self._compress_search_results(result, query, tool_name)
        else:
            compressed = result
        
        # NEW: Follow high-priority references
        if compressed and isinstance(compressed, list):
            additional = await self._follow_high_priority_references(compressed, query)
            if additional:
                # Add followed sources to results
                compressed.extend(additional)
                
                logger.info(
                    f"[AGENT-{self.agent_id}] Search returned {len(compressed) - len(additional)} results "
                    f"+ {len(additional)} followed references"
                )
        
        # Register all sources
        if self.source_registry:
            for item in (compressed if isinstance(compressed, list) else [compressed]):
                # ... existing registration code
        
        return compressed
```

### 5. Add configuration options

**File:** `config.py`

```python
DEEP_RESEARCH_V2_CONFIG = {
    # ... existing config
    
    # Source following configuration
    # NOTE: Disabled by default - this is an advanced feature that adds
    # additional tool calls and cost. Enable explicitly when needed.
    "source_following": {
        "enabled": False,  # OFF by default - opt-in feature
        "max_follows_per_search": 2,
        "max_total_follows": 5,
        "follow_priorities": ["high"],  # Which priorities to follow
        "preferred_domains": [
            ".gov", ".edu", "arxiv.org", "nature.com",
            "pubmed", "ncbi.nlm.nih.gov",
        ],
    },
}
```

### 6. Add config gate to source following logic

**File:** `researcher_agent.py`

The source following method must check the config gate before proceeding:

```python
async def _follow_high_priority_references(
    self,
    compressed_results: List[CompressedSource],
    original_query: str,
) -> List[CompressedSource]:
    """
    Follow high-priority references found in search results.
    
    NOTE: This feature is gated by config["source_following"]["enabled"].
    It is OFF by default to minimize cost and tool call overhead.
    """
    # CONFIG GATE - check if feature is enabled
    source_following_config = self.config.get("source_following", {})
    if not source_following_config.get("enabled", False):
        logger.debug(f"[AGENT-{self.agent_id}] Source following disabled by config")
        return []
    
    if self._total_follows >= self._max_total_follows:
        logger.debug(f"[AGENT-{self.agent_id}] Max follows reached, skipping")
        return []
    
    # ... rest of implementation
```

---

## Testing Strategy

```python
def test_reference_extraction():
    """Test that references are extracted from compressed content."""
    worker = WorkerService()
    
    content = """
    According to a 2024 study by MIT (https://arxiv.org/abs/2024.12345),
    quantum computing has advanced significantly. The official NIST report
    on quantum standards also confirms this trend.
    """
    
    compressed = await worker.compress_web_result(
        url="https://news.com/article",
        title="Quantum News",
        content=content,
        query_context="quantum computing advances",
    )
    
    assert len(compressed.referenced_sources) >= 1
    arxiv_ref = next((r for r in compressed.referenced_sources if "arxiv" in (r.url or "")), None)
    assert arxiv_ref is not None
    assert arxiv_ref.priority == "high"

def test_source_following_limits():
    """Test that source following respects limits."""
    agent = create_mock_agent()
    agent._max_total_follows = 3
    
    # Simulate multiple searches with references
    for _ in range(5):
        results = [create_mock_compressed_source_with_refs()]
        await agent._follow_high_priority_references(results, "test query")
    
    assert agent._total_follows <= 3

def test_provenance_tracking():
    """Test that followed sources track where they were discovered."""
    agent = create_mock_agent()
    
    results = [
        CompressedSource(
            url="https://news.com/article",
            referenced_sources=[
                ReferencedSource(
                    type="study",
                    url="https://arxiv.org/paper",
                    priority="high",
                )
            ],
            ...
        )
    ]
    
    additional = await agent._follow_high_priority_references(results, "test")
    
    assert len(additional) == 1
    assert additional[0].is_followed_reference
    assert additional[0].discovered_in == "https://news.com/article"
```

---

## Success Criteria

- [ ] References extracted during worker compression
- [ ] High-priority references automatically followed
- [ ] Following limited to 5 total per research session
- [ ] Provenance tracked (discovered_in field)
- [ ] Events emitted for observability
- [ ] Followed sources registered in source registry

---

## Files Modified

- `app/services/deep_research_v2/worker_service.py`
- `app/services/deep_research_v2/researcher_agent.py`
- `app/services/deep_research_v2/config.py`
- `app/services/deep_research_v2/models.py`

---

## Cost Impact

Each followed reference costs:
- 1 web_fetch call (Firecrawl)
- 1 worker compression call (~$0.0005)

With max 5 follows per research:
- Additional cost: ~$0.005-0.01 per research
- Significant quality improvement from primary sources

---

## Future Enhancements

1. **PDF handling**: Follow references to PDFs, extract text with PyPDF2
2. **Search for references**: If reference has title but no URL, search for it
3. **Citation graph**: Track citation relationships between sources
4. **Depth control**: Allow following references of references (depth > 1)

---

## Revision History

| Date | Change | Reason |
|------|--------|--------|
| 2026-01-21 | Added config gate with `enabled: False` default | Per feedback analysis: feature adds tool calls and cost, should be opt-in. Added explicit config check in `_follow_high_priority_references()` method. |
