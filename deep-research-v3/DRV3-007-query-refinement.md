# DRV3-007: Query Refinement on Poor Initial Results

## Priority: P2
## Estimated Time: 2-3 hours
## Dependencies: DRV3-000 (Preflight Alignment)

---

## Problem Statement

Currently, agents perform searches and work with whatever results they get:

```python
# Agent searches
result = await self.execute_tool("web_search", {"query": "quantum computing basics"})
# Uses results regardless of quality
```

Problems:
1. If initial searches return low-quality results, agent proceeds anyway
2. No mechanism to reformulate queries that fail
3. Agent can't distinguish "bad search" from "no information exists"

Real research agents (Perplexity, OpenAI) **refine queries** when initial results are poor.

---

## Solution

Add query refinement capability:
1. Evaluate search result quality after each search
2. If results are poor (low relevance, few results), reformulate query
3. Limit refinement attempts to prevent loops
4. Track refinement in search records for transparency

---

## Design Decision: How Refinements Count Toward Search Limits

**Question:** Do refined queries count toward the minimum search requirement (5 searches)?

**Decision:** Track separately, count only original queries toward minimum.

**Rationale:**
- Refinements are system-initiated, not agent-initiated research decisions
- Counting all calls would unfairly penalize agents who encounter poor initial results
- Separate tracking provides full visibility while maintaining honest enforcement
- Prevents gaming (agent can't skip research by triggering refinements)

**Implementation:**

```python
class SearchRecord(BaseModel):
    refinement_attempt: int = 0  # 0 = original, 1+ = refined
    original_query: Optional[str] = None
    
    @property
    def is_original(self) -> bool:
        """True if this is an original search, not a refinement."""
        return self.refinement_attempt == 0

# In validation (DRV3-004):
def _check_min_searches(self, searches: List[SearchRecord]) -> ValidationCheck:
    # Count only original searches toward minimum
    original_searches = [s for s in searches if s.is_original]
    actual = len(original_searches)
    # ... rest of validation
```

---

## Implementation Steps

### 1. Add result quality evaluation

**File:** `researcher_agent.py`

```python
def _evaluate_search_quality(
    self,
    query: str,
    results: List[CompressedSource],
) -> Tuple[bool, str]:
    """
    Evaluate if search results are good enough.
    
    Returns:
        (is_good_enough, reason)
    """
    if not results:
        return False, "No results returned"
    
    # Check result count
    if len(results) < 3:
        return False, f"Only {len(results)} results"
    
    # Check relevance scores (from worker compression)
    relevance_scores = [r.relevance_score for r in results if hasattr(r, 'relevance_score')]
    if relevance_scores:
        avg_relevance = sum(relevance_scores) / len(relevance_scores)
        if avg_relevance < 0.3:
            return False, f"Low average relevance: {avg_relevance:.2f}"
    
    # Check if results have substantive content
    empty_results = sum(1 for r in results if not getattr(r, 'key_claims', None))
    if empty_results > len(results) * 0.7:
        return False, "Most results lack substantive content"
    
    # Check source diversity
    domains = set()
    for r in results:
        url = getattr(r, 'url', None) or (r.get('url') if isinstance(r, dict) else None)
        if url:
            from urllib.parse import urlparse
            domain = urlparse(url).netloc
            domains.add(domain)
    
    if len(domains) == 1:
        return False, "All results from single domain"
    
    return True, "Results look good"
```

### 2. Add query reformulation logic

**File:** `researcher_agent.py`

```python
async def _reformulate_query(
    self,
    original_query: str,
    reason: str,
    attempt: int,
) -> str:
    """
    Reformulate a search query that returned poor results.
    
    Uses LLM to generate alternative query.
    """
    prompt = f"""The search query "{original_query}" returned poor results.
Reason: {reason}

Generate an alternative search query that might yield better results.
Consider:
- Using different keywords or synonyms
- Being more or less specific
- Adding context words
- Removing ambiguous terms

Output ONLY the new query, nothing else."""

    response = await self.llm_service.get_completion(
        model="openai/gpt-4o-mini",  # Use cheap model for reformulation
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,  # Some creativity
        max_tokens=100,
    )
    
    new_query = response.get("content", "").strip()
    
    # Clean up - remove quotes if present
    new_query = new_query.strip('"\'')
    
    logger.info(
        f"[AGENT-{self.agent_id}] Query reformulation attempt {attempt}: "
        f"'{original_query}' -> '{new_query}'"
    )
    
    return new_query
```

### 3. Integrate into execute_tool with refinement loop

**File:** `researcher_agent.py`

```python
async def execute_tool(self, tool_name: str, arguments: dict) -> Any:
    # ... existing code
    
    if tool_name == "web_search":
        original_query = arguments.get("query", "")
        query = original_query
        max_refinements = 2
        refinement_count = 0
        last_reason = None
        
        while refinement_count <= max_refinements:
            result = await execute_tool(
                tool_name=tool_name,
                arguments={"query": query},
                user_id=self.user_id,
            )
            
            # Compress results
            if self.worker and result:
                compressed = await self._compress_search_results(result, query, tool_name)
            else:
                compressed = result
            
            # Evaluate quality
            is_good, reason = self._evaluate_search_quality(query, compressed)
            last_reason = reason
            
            if is_good or refinement_count >= max_refinements:
                # Track search in records
                # Note: Both original and refined searches are recorded,
                # but is_original property distinguishes them for counting
                self.searches_performed.append(SearchRecord(
                    query=query,
                    search_type=self._classify_search_type(query),
                    phase=self._estimate_phase(),
                    results_count=len(compressed) if compressed else 0,
                    refinement_attempt=refinement_count,
                    original_query=original_query if refinement_count > 0 else None,
                    refinement_reason=last_reason if refinement_count > 0 else None,
                ))
                
                if refinement_count > 0:
                    logger.info(
                        f"[AGENT-{self.agent_id}] Query refined {refinement_count} times, "
                        f"final: '{query}' (original: '{original_query}')"
                    )
                
                return compressed
            
            # Emit refinement event before reformulating
            if self.emit_event:
                await self.emit_event({
                    "type": "deep_v2_query_refined",
                    "agent_id": self.agent_id,
                    "original_query": original_query,
                    "current_query": query,
                    "reason": reason,
                    "attempt": refinement_count + 1,
                })
            
            # Reformulate and retry
            refinement_count += 1
            query = await self._reformulate_query(query, reason, refinement_count)
        
        # Should not reach here, but return whatever we have
        return compressed
    
    # ... rest of execute_tool
```

### 4. Update SearchRecord model

**File:** `models.py`

```python
class SearchRecord(BaseModel):
    """Record of a search performed during research."""
    query: str
    search_type: SearchType
    phase: int
    results_count: int
    strategy_type: str = "general"
    tool_name: str = "web_search"
    
    # Refinement tracking
    refinement_attempt: int = 0  # 0 = original, 1+ = refined
    original_query: Optional[str] = None  # Set if this was refined
    refinement_reason: Optional[str] = None  # Why refinement was triggered
    
    @property
    def is_original(self) -> bool:
        """
        True if this is an original search, not a refinement.
        
        Used for counting toward minimum search requirements.
        Only original searches count - refinements are system-initiated
        attempts to improve results, not agent research decisions.
        """
        return self.refinement_attempt == 0
```

### 5. Update validation to use is_original

**File:** `validation.py`

Update `_check_min_searches` to count only original searches:

```python
def _check_min_searches(self, searches: List[SearchRecord]) -> ValidationCheck:
    """Check minimum search count (original searches only)."""
    min_required = self.config.get("min_searches", 5)
    
    # Count only original searches, not refinements
    original_searches = [s for s in searches if s.is_original]
    actual = len(original_searches)
    total = len(searches)
    
    if actual >= min_required:
        message = f"Performed {actual} original searches"
        if total > actual:
            message += f" ({total - actual} refinements)"
        
        return ValidationCheck(
            name="min_searches",
            status=ValidationStatus.PASS,
            expected=f">= {min_required}",
            actual=str(actual),
            message=message,
        )
    else:
        return ValidationCheck(
            name="min_searches",
            status=ValidationStatus.FAIL,
            expected=f">= {min_required}",
            actual=str(actual),
            message=f"Only {actual} original searches, need at least {min_required}",
            repair_hint=f"Perform {min_required - actual} more searches to gather additional evidence.",
        )
```

---

## Testing Strategy

```python
def test_search_quality_evaluation():
    """Test that poor results are correctly identified."""
    agent = create_mock_agent()
    
    # Empty results
    is_good, reason = agent._evaluate_search_quality("test", [])
    assert not is_good
    assert "No results" in reason
    
    # Low relevance
    low_rel_results = [
        CompressedSource(url="http://a.com", relevance_score=0.1, key_claims=[], ...)
        for _ in range(5)
    ]
    is_good, reason = agent._evaluate_search_quality("test", low_rel_results)
    assert not is_good
    assert "relevance" in reason.lower()

def test_query_reformulation():
    """Test that reformulated queries are different and sensible."""
    agent = create_mock_agent()
    
    new_query = await agent._reformulate_query(
        "quantum computing",
        "Only 2 results",
        attempt=1,
    )
    
    assert new_query != "quantum computing"
    assert len(new_query) > 5

def test_refinement_limit():
    """Test that refinement stops after max attempts."""
    # Mock search to always return poor results
    agent = create_mock_agent()
    agent._evaluate_search_quality = Mock(return_value=(False, "Poor results"))
    
    result = await agent.execute_tool("web_search", {"query": "test"})
    
    # Should have 3 search records: original + 2 refinements
    assert len(agent.searches_performed) == 3
    assert agent.searches_performed[0].refinement_attempt == 0
    assert agent.searches_performed[1].refinement_attempt == 1
    assert agent.searches_performed[2].refinement_attempt == 2

def test_original_search_counting():
    """Test that only original searches count toward minimum."""
    searches = [
        SearchRecord(query="q1", refinement_attempt=0, ...),  # Original
        SearchRecord(query="q1-refined", refinement_attempt=1, original_query="q1", ...),
        SearchRecord(query="q2", refinement_attempt=0, ...),  # Original
        SearchRecord(query="q3", refinement_attempt=0, ...),  # Original
    ]
    
    original = [s for s in searches if s.is_original]
    assert len(original) == 3  # Only 3 originals, not 4 total

def test_validation_counts_original_only():
    """Validation should count only original searches toward minimum."""
    validator = ReportValidator({"min_searches": 5})
    
    # 3 original + 4 refinements = 7 total, but only 3 count
    searches = [
        SearchRecord(query=f"q{i}", refinement_attempt=0, ...) for i in range(3)
    ] + [
        SearchRecord(query=f"r{i}", refinement_attempt=1, original_query=f"q{i%3}", ...)
        for i in range(4)
    ]
    
    result = validator.validate(create_mock_report(), searches)
    
    # Should fail - only 3 original searches
    min_check = next(c for c in result.checks if c.name == "min_searches")
    assert min_check.status == ValidationStatus.FAIL
    assert min_check.actual == "3"
```

---

## Success Criteria

- [ ] Search result quality evaluated after each search
- [ ] Poor results trigger query reformulation
- [ ] Max 2 refinement attempts per search
- [ ] Refinements tracked in SearchRecord with `is_original` property
- [ ] Only original searches count toward minimum (validation updated)
- [ ] Events emitted for observability
- [ ] Telemetry shows refinement rate and reasons

---

## Files Modified

- `app/services/deep_research_v2/researcher_agent.py`
- `app/services/deep_research_v2/models.py`
- `app/services/deep_research_v2/validation.py` (update min_searches check)

---

## Cost Impact

Each refinement adds:
- 1 GPT-4o-mini call for reformulation (~$0.0001)
- 1 additional web search (Firecrawl cost)

Estimated: ~$0.001-0.002 per refinement, max $0.004 per agent.

Total potential increase: ~$0.016 per research (if all 4 agents hit max refinements).

---

## Revision History

| Date | Change | Rationale |
|------|--------|-----------|
| 2025-01-21 | Added design decision on refinement counting | Code review requested explicit decision |
| 2025-01-21 | Added `is_original` property to SearchRecord | Enables clean separation of original vs refined |
| 2025-01-21 | Updated validation to count original searches only | Ensures honest enforcement while allowing refinement |
| 2025-01-21 | Added `refinement_reason` field | Better telemetry on why refinements occur |
| 2025-01-21 | Updated tests for original counting | Verify behavior matches design decision |
