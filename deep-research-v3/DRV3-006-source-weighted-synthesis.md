# DRV3-006: Source-Weighted Synthesis

## Priority: P1
## Estimated Time: 2-3 hours
## Dependencies: DRV3-002, DRV3-003 (Source Registry)

---

## Problem Statement

Currently, synthesis treats all findings equally regardless of source quality:

```python
# Current synthesis just concatenates findings
for report in reports:
    for finding in report.findings:
        all_findings.append(finding)  # No weighting
```

A finding backed by arxiv.org (Tier 1) is given the same weight as one from reddit.com (Tier 3). This undermines research quality - the whole point of credibility tiers is to inform confidence.

---

## Solution

Implement source-weighted synthesis:
1. Calculate confidence scores for findings based on source credibility
2. Weight consensus detection by source quality
3. Prioritize high-credibility findings in synthesis output
4. Surface credibility context in the final report

---

## Implementation Steps

### 1. Add confidence scoring to findings

**File:** `synthesis_service.py`

```python
from app.services.deep_research_v2.source_registry import SourceRegistry

class SynthesisService:
    
    def _calculate_finding_confidence(
        self,
        finding: StructuredFinding,
        source_registry: SourceRegistry,
    ) -> float:
        """
        Calculate confidence score for a finding based on source credibility.
        
        Returns:
            Score from 0.0 to 1.0
        """
        if not finding.source_ids or not source_registry:
            # No sources cited - low confidence
            return 0.3
        
        # Average credibility weight of cited sources
        weights = []
        for source_id in finding.source_ids:
            weight = source_registry.get_source_credibility_weight(source_id)
            weights.append(weight)
        
        if not weights:
            return 0.3
        
        avg_weight = sum(weights) / len(weights)
        
        # Bonus for multiple sources (corroboration)
        if len(weights) >= 2:
            avg_weight = min(1.0, avg_weight + 0.1)
        if len(weights) >= 3:
            avg_weight = min(1.0, avg_weight + 0.1)
        
        return avg_weight
    
    def _score_all_findings(
        self,
        reports: List[ResearchReport],
        source_registry: SourceRegistry,
    ) -> List[Tuple[StructuredFinding, float, int]]:
        """
        Score all findings across reports.
        
        Returns:
            List of (finding, confidence_score, agent_id) tuples, sorted by score
        """
        scored = []
        
        for report in reports:
            for finding in report.findings:
                score = self._calculate_finding_confidence(finding, source_registry)
                scored.append((finding, score, report.agent_id))
        
        # Sort by confidence score (highest first)
        scored.sort(key=lambda x: x[1], reverse=True)
        
        return scored
```

### 2. Update consensus detection to use weighted matching

**File:** `synthesis_service.py`

```python
def _detect_consensus_weighted(
    self,
    scored_findings: List[Tuple[StructuredFinding, float, int]],
    source_registry: SourceRegistry,
) -> List[Dict]:
    """
    Detect consensus findings with credibility weighting.
    
    A claim is consensus if:
    1. Multiple agents report similar findings (semantic match)
    2. Combined credibility weight exceeds threshold
    
    Returns:
        List of consensus findings with confidence scores
    """
    consensus = []
    used_findings = set()
    
    for i, (finding1, score1, agent1) in enumerate(scored_findings):
        if i in used_findings:
            continue
        
        # Find similar findings from other agents
        similar = [(finding1, score1, agent1)]
        similar_indices = [i]
        
        for j, (finding2, score2, agent2) in enumerate(scored_findings):
            if j <= i or j in used_findings or agent2 == agent1:
                continue
            
            # Semantic similarity check (simple for now)
            if self._claims_are_similar(finding1.claim, finding2.claim):
                similar.append((finding2, score2, agent2))
                similar_indices.append(j)
        
        # If multiple agents agree, it's consensus
        if len(similar) >= 2:
            # Calculate weighted consensus score
            total_weight = sum(s[1] for s in similar)
            avg_weight = total_weight / len(similar)
            
            # Multi-agent bonus
            multi_agent_bonus = (len(similar) - 1) * 0.1
            consensus_score = min(1.0, avg_weight + multi_agent_bonus)
            
            consensus.append({
                "claim": finding1.claim,  # Use highest-scored finding's claim
                "evidence": finding1.evidence,
                "confidence_score": consensus_score,
                "agent_count": len(similar),
                "agents": [s[2] for s in similar],
                "source_ids": list(set(
                    sid for f, _, _ in similar for sid in f.source_ids
                )),
            })
            
            # Mark as used
            for idx in similar_indices:
                used_findings.add(idx)
    
    # Sort by confidence
    consensus.sort(key=lambda x: x["confidence_score"], reverse=True)
    
    return consensus

def _claims_are_similar(self, claim1: str, claim2: str) -> bool:
    """
    Check if two claims are semantically similar.
    
    Simple implementation using keyword overlap.
    Could upgrade to embedding similarity later.
    """
    # Normalize
    words1 = set(claim1.lower().split())
    words2 = set(claim2.lower().split())
    
    # Remove stopwords
    stopwords = {"the", "a", "an", "is", "are", "was", "were", "be", "been", 
                 "being", "have", "has", "had", "do", "does", "did", "will",
                 "would", "could", "should", "may", "might", "must", "shall",
                 "to", "of", "in", "for", "on", "with", "at", "by", "from",
                 "that", "this", "these", "those", "it", "its"}
    
    words1 = words1 - stopwords
    words2 = words2 - stopwords
    
    # Calculate Jaccard similarity
    if not words1 or not words2:
        return False
    
    intersection = len(words1 & words2)
    union = len(words1 | words2)
    
    similarity = intersection / union
    
    return similarity >= 0.4  # 40% overlap threshold
```

### 3. Update synthesis prompt to include credibility context

**File:** `synthesis_service.py`

```python
def _build_synthesis_prompt(
    self,
    query: str,
    scored_findings: List[Tuple[StructuredFinding, float, int]],
    consensus: List[Dict],
    source_registry: SourceRegistry,
) -> str:
    """Build synthesis prompt with credibility weighting context."""
    
    # Format high-confidence findings
    high_conf = [f for f in scored_findings if f[1] >= 0.7]
    med_conf = [f for f in scored_findings if 0.4 <= f[1] < 0.7]
    low_conf = [f for f in scored_findings if f[1] < 0.4]
    
    prompt = f"""Synthesize research findings on: {query}

## Consensus Findings (Multiple Agents Agree)
{self._format_consensus(consensus)}

## High-Confidence Findings (Tier 1-2 Sources)
{self._format_findings(high_conf)}

## Medium-Confidence Findings
{self._format_findings(med_conf)}

## Lower-Confidence Findings (Single/Tier 3-4 Sources)
{self._format_findings(low_conf)}

## Sources by Credibility
{source_registry.format_citations_for_synthesis()}

---

Generate a synthesis that:
1. Leads with consensus and high-confidence findings
2. Clearly attributes claims to their credibility level
3. Notes where findings have strong vs weak source support
4. Flags any claims that contradict high-credibility sources
5. Uses citation format [N] for source references

Output format:
- Executive Summary (2-3 sentences, focus on high-confidence findings)
- Key Findings (prioritized by confidence)
- Areas of Agreement (consensus)
- Areas of Uncertainty (conflicting or low-confidence)
- Recommendations for Further Research
"""
    
    return prompt
```

### 4. Add confidence scores to synthesis output

**File:** `models.py`

```python
class SynthesisResult(BaseModel):
    """Result of synthesis with confidence scoring."""
    synthesis_text: str
    word_count: int
    generation_time: float
    
    # Structured findings with confidence
    consensus_findings: List[Dict] = Field(default_factory=list)
    high_confidence_findings: List[Dict] = Field(default_factory=list)
    low_confidence_findings: List[Dict] = Field(default_factory=list)
    
    # Existing fields
    disagreements: List[Dict] = Field(default_factory=list)
    cross_cutting_insights: List[str] = Field(default_factory=list)
    
    # NEW: Overall research confidence
    overall_confidence: float = 0.5  # 0.0-1.0
    confidence_explanation: str = ""
```

---

## Testing Strategy

```python
def test_finding_confidence_scoring():
    """Findings with Tier 1 sources should score higher."""
    registry = SourceRegistry("test")
    
    # Add Tier 1 source
    tier1_id = registry.register_source("https://arxiv.org/paper", "Paper", "web_search", "q")
    
    # Add Tier 3 source
    tier3_id = registry.register_source("https://reddit.com/post", "Post", "web_search", "q")
    
    service = SynthesisService()
    
    finding_tier1 = StructuredFinding(
        claim="Claim A",
        evidence="Evidence",
        confidence=ConfidenceLevel.HIGH,
        source_ids=[tier1_id],
    )
    
    finding_tier3 = StructuredFinding(
        claim="Claim B",
        evidence="Evidence",
        confidence=ConfidenceLevel.HIGH,
        source_ids=[tier3_id],
    )
    
    score1 = service._calculate_finding_confidence(finding_tier1, registry)
    score3 = service._calculate_finding_confidence(finding_tier3, registry)
    
    assert score1 > score3

def test_consensus_detection_weighted():
    """Consensus should consider source credibility."""
    # Create findings from multiple agents with same claim
    # Verify consensus is detected
    # Verify confidence score reflects source quality

def test_synthesis_prioritizes_high_confidence():
    """Synthesis should lead with high-confidence findings."""
    # Generate synthesis
    # Verify high-confidence findings appear first
    # Verify low-confidence findings are clearly labeled
```

---

## Success Criteria

- [ ] Findings scored by source credibility (0.0-1.0)
- [ ] Consensus detection uses weighted matching
- [ ] Synthesis prioritizes high-confidence findings
- [ ] Output includes confidence scores
- [ ] Low-confidence findings clearly labeled

---

## Files Modified

- `app/services/deep_research_v2/synthesis_service.py`
- `app/services/deep_research_v2/models.py`

---

## Future Enhancement

Could upgrade `_claims_are_similar()` to use embedding similarity:

```python
# Future: Use embeddings for better semantic matching
from sentence_transformers import SentenceTransformer

model = SentenceTransformer('all-MiniLM-L6-v2')

def _claims_are_similar_embedding(self, claim1: str, claim2: str) -> bool:
    embeddings = model.encode([claim1, claim2])
    similarity = cosine_similarity([embeddings[0]], [embeddings[1]])[0][0]
    return similarity >= 0.7
```

This would catch semantic equivalence that keyword matching misses.
