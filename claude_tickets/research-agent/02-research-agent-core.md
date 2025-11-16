# Ticket 02: Create Core DeepResearchAgent Class

## Objective
Build the foundational `DeepResearchAgent` class that orchestrates the deep research workflow using DeepSeek V3.

## Context
- **Previous**: Ticket 01 configured DeepSeek V3 model
- **This ticket**: Create the main research agent class with iteration loop
- **Next**: Ticket 03 will add the research planning layer

## Architecture

The `DeepResearchAgent` is the orchestrator that:
1. Manages research iterations (up to 5 rounds)
2. Calls DeepSeek V3 for analysis
3. Tracks hypothesis refinement
4. Determines convergence (when research is "complete")
5. Returns structured research reports

## Implementation

### File: `backend/app/services/research/deep_research_agent.py` (create new)

```python
"""
Deep Research Agent using DeepSeek V3
Orchestrates multi-iteration research workflow
"""

import time
import asyncio
from typing import List, Dict, Optional
from dataclasses import dataclass, field
from datetime import datetime

from app.config import settings
from app.services.llm_service import LLMService
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ResearchEvidence:
    """Single piece of evidence from research"""
    content: str
    source_url: str
    source_type: str  # "docs", "github", "blog", "forum", "paper"
    timestamp: datetime
    credibility_score: float = 0.5  # Will be set by EvidenceScorer (Ticket 06)


@dataclass
class ResearchHypothesis:
    """Current state of research hypothesis"""
    iteration: int
    query: str
    hypothesis: str
    confidence: float
    evidence: List[ResearchEvidence] = field(default_factory=list)
    evidence_gaps: List[str] = field(default_factory=list)
    follow_up_queries: List[str] = field(default_factory=list)


@dataclass
class ResearchReport:
    """Final research output"""
    query: str
    final_hypothesis: str
    confidence: float
    iterations_used: int
    total_evidence_count: int
    key_findings: List[str]
    evidence_sources: List[str]
    recommendations: List[str]
    uncertainties: List[str]
    time_taken_seconds: float
    cost_estimate: float


class DeepResearchAgent:
    """
    Deep research agent using DeepSeek V3 for technical investigation.
    
    Implements iterative research loop:
    1. Generate hypothesis
    2. Gather evidence (dual-channel retrieval - Ticket 04)
    3. Analyze evidence with DeepSeek V3
    4. Refine hypothesis
    5. Repeat until confident or max iterations reached
    """
    
    def __init__(self):
        self.llm_service = LLMService()
        self.max_iterations = settings.research_max_iterations
        self.min_confidence = settings.research_min_confidence
        self.timeout = settings.research_timeout_seconds
    
    async def investigate(
        self, 
        query: str,
        context: Optional[str] = None
    ) -> ResearchReport:
        """
        Main research entry point.
        
        Args:
            query: Research question (e.g., "Compare Tauri vs Electron for AI apps")
            context: Optional conversation context for better understanding
            
        Returns:
            ResearchReport with findings, confidence, recommendations
        """
        start_time = time.time()
        
        logger.info(f"🔬 Starting deep research: {query}")
        
        # Initialize hypothesis
        hypothesis = ResearchHypothesis(
            iteration=0,
            query=query,
            hypothesis=query,  # Initial hypothesis = the question
            confidence=0.0,
            evidence=[],
            evidence_gaps=[],
            follow_up_queries=[]
        )
        
        # Research iteration loop
        for iteration in range(self.max_iterations):
            logger.info(f"📊 Research iteration {iteration + 1}/{self.max_iterations}")
            
            # Check timeout
            elapsed = time.time() - start_time
            if elapsed > self.timeout:
                logger.warning(f"⏰ Research timeout after {elapsed:.1f}s")
                break
            
            # Update iteration count
            hypothesis.iteration = iteration + 1
            
            # TODO (Ticket 04): Dual-channel retrieval
            # For now, we'll use placeholder evidence
            evidence = await self._gather_evidence_placeholder(hypothesis.hypothesis)
            hypothesis.evidence.extend(evidence)
            
            # Analyze evidence with DeepSeek V3
            analysis = await self._analyze_evidence(hypothesis, query, context)
            
            # Update hypothesis based on analysis
            hypothesis = self._update_hypothesis(hypothesis, analysis)
            
            # Log progress
            logger.info(
                f"  Confidence: {hypothesis.confidence:.2f}, "
                f"Evidence: {len(hypothesis.evidence)}, "
                f"Gaps: {len(hypothesis.evidence_gaps)}"
            )
            
            # Check convergence
            if self._has_converged(hypothesis):
                logger.info(f"✅ Research converged at iteration {iteration + 1}")
                break
        
        # TODO (Ticket 07): Run critic review
        # critique = await self._run_critic(hypothesis)
        
        # Generate final report
        report = await self._synthesize_report(
            query=query,
            hypothesis=hypothesis,
            time_taken=time.time() - start_time
        )
        
        logger.info(
            f"🎯 Research complete: {report.iterations_used} iterations, "
            f"{report.confidence:.2f} confidence, {report.time_taken_seconds:.1f}s"
        )
        
        return report
    
    async def _gather_evidence_placeholder(self, query: str) -> List[ResearchEvidence]:
        """
        Placeholder for evidence gathering.
        Will be replaced by Ticket 04 (Dual-Channel Retrieval)
        """
        # Simulate evidence gathering
        await asyncio.sleep(0.5)
        
        return [
            ResearchEvidence(
                content=f"Placeholder evidence for: {query}",
                source_url="https://example.com/placeholder",
                source_type="docs",
                timestamp=datetime.now(),
                credibility_score=0.7
            )
        ]
    
    async def _analyze_evidence(
        self,
        hypothesis: ResearchHypothesis,
        original_query: str,
        context: Optional[str]
    ) -> Dict:
        """
        Use DeepSeek V3 to analyze evidence and refine hypothesis.
        
        This is the CORE reasoning step of the research agent.
        """
        
        # Format evidence for analysis
        evidence_text = self._format_evidence(hypothesis.evidence)
        
        # Build analysis prompt
        analysis_prompt = f"""You are a deep research assistant analyzing technical information.

**Original Research Query**: {original_query}

**Current Hypothesis** (Iteration {hypothesis.iteration}):
{hypothesis.hypothesis}

**Evidence Gathered** ({len(hypothesis.evidence)} sources):
{evidence_text}

**Your Task**:
1. **Cross-check evidence**: Do sources agree? Any contradictions?
2. **Assess credibility**: Which sources are most reliable?
3. **Identify gaps**: What key information is missing?
4. **Update hypothesis**: Refine based on evidence
5. **Determine confidence**: Rate 0.0-1.0 based on evidence quality/coverage
6. **Generate follow-ups**: If confidence < 0.85, what should we research next?

**Required Output Format (JSON)**:
{{
  "updated_hypothesis": "Refined hypothesis based on evidence",
  "confidence": 0.75,
  "key_findings": ["Finding 1", "Finding 2", "Finding 3"],
  "contradictions": ["Source A says X, but Source B says Y"],
  "evidence_gaps": ["Missing: performance benchmarks", "Missing: security considerations"],
  "follow_up_queries": ["Query 1 to fill gaps", "Query 2"],
  "reasoning": "Brief explanation of confidence level and gaps"
}}

Respond ONLY with valid JSON. No markdown, no explanation outside the JSON.
"""
        
        # Add context if provided
        if context:
            analysis_prompt = f"**Conversation Context**:\n{context}\n\n" + analysis_prompt
        
        # Call DeepSeek V3
        response = await self.llm_service.research_chat(
            messages=[
                {
                    "role": "system",
                    "content": "You are a meticulous research analyst. Always respond with valid JSON."
                },
                {
                    "role": "user",
                    "content": analysis_prompt
                }
            ],
            temperature=0.2,  # Lower temperature for accuracy
            max_tokens=3000
        )
        
        # Parse JSON response
        import json
        try:
            analysis = json.loads(response.choices[0].message.content)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse DeepSeek response as JSON: {e}")
            # Fallback to basic parsing
            analysis = {
                "updated_hypothesis": hypothesis.hypothesis,
                "confidence": 0.5,
                "key_findings": [],
                "evidence_gaps": ["Failed to parse analysis"],
                "follow_up_queries": []
            }
        
        return analysis
    
    def _update_hypothesis(
        self,
        hypothesis: ResearchHypothesis,
        analysis: Dict
    ) -> ResearchHypothesis:
        """Update hypothesis based on DeepSeek analysis"""
        
        hypothesis.hypothesis = analysis.get("updated_hypothesis", hypothesis.hypothesis)
        hypothesis.confidence = analysis.get("confidence", 0.5)
        hypothesis.evidence_gaps = analysis.get("evidence_gaps", [])
        hypothesis.follow_up_queries = analysis.get("follow_up_queries", [])
        
        return hypothesis
    
    def _has_converged(self, hypothesis: ResearchHypothesis) -> bool:
        """
        Check if research has converged (can stop iterating).
        
        Converged when:
        - Confidence >= min_confidence (0.85 default)
        - No critical evidence gaps
        - Max iterations not yet reached
        """
        return (
            hypothesis.confidence >= self.min_confidence
            and len(hypothesis.evidence_gaps) == 0
        )
    
    def _format_evidence(self, evidence: List[ResearchEvidence]) -> str:
        """Format evidence for DeepSeek analysis"""
        
        formatted = []
        for i, ev in enumerate(evidence, 1):
            formatted.append(
                f"[{i}] Source: {ev.source_type} ({ev.source_url})\n"
                f"    Credibility: {ev.credibility_score:.2f}\n"
                f"    Content: {ev.content[:500]}..."  # Truncate long content
            )
        
        return "\n\n".join(formatted)
    
    async def _synthesize_report(
        self,
        query: str,
        hypothesis: ResearchHypothesis,
        time_taken: float
    ) -> ResearchReport:
        """
        Generate final research report.
        
        TODO (Ticket 11): Use structured templates for better formatting
        """
        
        # Extract unique sources
        sources = list(set([ev.source_url for ev in hypothesis.evidence]))
        
        # Estimate cost (very rough - will be improved in Ticket 15)
        # Assume ~40K input tokens per iteration, 3K output
        input_tokens = hypothesis.iteration * 40000
        output_tokens = hypothesis.iteration * 3000
        cost = (input_tokens / 1_000_000 * 0.24) + (output_tokens / 1_000_000 * 0.84)
        
        return ResearchReport(
            query=query,
            final_hypothesis=hypothesis.hypothesis,
            confidence=hypothesis.confidence,
            iterations_used=hypothesis.iteration,
            total_evidence_count=len(hypothesis.evidence),
            key_findings=["Placeholder findings - will be extracted from analysis"],
            evidence_sources=sources,
            recommendations=["Placeholder recommendations"],
            uncertainties=hypothesis.evidence_gaps,
            time_taken_seconds=time_taken,
            cost_estimate=cost
        )
```

### File: `backend/app/services/research/__init__.py` (create new)

```python
"""Research agent services"""

from .deep_research_agent import DeepResearchAgent, ResearchReport

__all__ = ["DeepResearchAgent", "ResearchReport"]
```

## Testing

### File: `backend/tests/test_deep_research_agent.py`

```python
import pytest
from app.services.research.deep_research_agent import (
    DeepResearchAgent,
    ResearchHypothesis,
    ResearchEvidence
)
from datetime import datetime

@pytest.mark.asyncio
async def test_research_agent_initialization():
    """Test agent initializes correctly"""
    agent = DeepResearchAgent()
    
    assert agent.max_iterations == 5
    assert agent.min_confidence == 0.85
    assert agent.llm_service is not None

@pytest.mark.asyncio
async def test_basic_research_flow():
    """Test basic research with placeholder evidence"""
    agent = DeepResearchAgent()
    
    report = await agent.investigate(query="What is 2+2?")
    
    assert report is not None
    assert report.query == "What is 2+2?"
    assert report.iterations_used >= 1
    assert report.confidence >= 0.0
    assert report.time_taken_seconds >= 0

@pytest.mark.asyncio
async def test_convergence_logic():
    """Test that research stops when confident"""
    agent = DeepResearchAgent()
    
    # Create high-confidence hypothesis
    hypothesis = ResearchHypothesis(
        iteration=1,
        query="Test",
        hypothesis="High confidence test",
        confidence=0.95,  # Above min_confidence
        evidence=[],
        evidence_gaps=[],  # No gaps
        follow_up_queries=[]
    )
    
    converged = agent._has_converged(hypothesis)
    assert converged is True

@pytest.mark.asyncio
async def test_no_convergence():
    """Test that research continues with low confidence"""
    agent = DeepResearchAgent()
    
    # Create low-confidence hypothesis
    hypothesis = ResearchHypothesis(
        iteration=1,
        query="Test",
        hypothesis="Low confidence test",
        confidence=0.5,  # Below min_confidence
        evidence=[],
        evidence_gaps=["Missing data"],
        follow_up_queries=[]
    )
    
    converged = agent._has_converged(hypothesis)
    assert converged is False

@pytest.mark.asyncio  
async def test_evidence_formatting():
    """Test evidence is formatted correctly for DeepSeek"""
    agent = DeepResearchAgent()
    
    evidence = [
        ResearchEvidence(
            content="Test content 1",
            source_url="https://example.com/1",
            source_type="docs",
            timestamp=datetime.now(),
            credibility_score=0.9
        ),
        ResearchEvidence(
            content="Test content 2",
            source_url="https://example.com/2",
            source_type="github",
            timestamp=datetime.now(),
            credibility_score=0.8
        )
    ]
    
    formatted = agent._format_evidence(evidence)
    
    assert "example.com/1" in formatted
    assert "example.com/2" in formatted
    assert "docs" in formatted
    assert "github" in formatted
```

**Run tests:**

```bash
cd backend
pytest tests/test_deep_research_agent.py -v
```

## Manual Testing

**Test the agent with a simple query:**

```python
# In Python REPL or test script
import asyncio
from app.services.research.deep_research_agent import DeepResearchAgent

async def test_research():
    agent = DeepResearchAgent()
    
    report = await agent.investigate(
        query="What are the key differences between Tauri and Electron?"
    )
    
    print(f"Query: {report.query}")
    print(f"Iterations: {report.iterations_used}")
    print(f"Confidence: {report.confidence}")
    print(f"Time taken: {report.time_taken_seconds:.2f}s")
    print(f"Cost estimate: ${report.cost_estimate:.4f}")
    print(f"\nFinal hypothesis:\n{report.final_hypothesis}")

asyncio.run(test_research())
```

## Verification Checklist

- [ ] `backend/app/services/research/deep_research_agent.py` created
- [ ] `DeepResearchAgent` class with iteration loop
- [ ] Data classes: `ResearchEvidence`, `ResearchHypothesis`, `ResearchReport`
- [ ] `investigate()` method orchestrates research flow
- [ ] `_analyze_evidence()` calls DeepSeek V3 with structured prompt
- [ ] Convergence logic (`_has_converged()`) works
- [ ] Evidence formatting for DeepSeek analysis
- [ ] All tests pass
- [ ] Manual test completes successfully (even with placeholder evidence)

## Success Criteria

1. ✅ Research agent can run full iteration loop (1-5 iterations)
2. ✅ Calls DeepSeek V3 successfully for evidence analysis
3. ✅ Converges when confidence threshold reached
4. ✅ Returns structured `ResearchReport`
5. ✅ Handles timeouts gracefully
6. ✅ All unit tests pass
7. ✅ Manual test shows iteration progression

## Known Limitations (To Be Fixed)

- **Placeholder evidence**: Using fake evidence until Ticket 04 adds real retrieval
- **No critic**: Ticket 07 will add research quality review
- **Basic report**: Ticket 11 will add structured templates
- **Cost estimation rough**: Ticket 15 will add accurate tracking

## Cost Impact

**Per research session** (with placeholder evidence):
- 5 iterations × 40K tokens input × $0.24/M = $0.048
- 5 iterations × 3K tokens output × $0.84/M = $0.013
- **Total: ~$0.06 per research query**

With caching (OpenRouter automatic):
- **Total: ~$0.03 per research query**

## Next Ticket

After this ticket is complete, proceed to **Ticket 03: Implement Research Planning Layer** which will add intelligent query generation and research strategy.

## Notes

- **DeepSeek V3's 163K context** allows fitting all evidence in a single request
- **Temperature 0.2** ensures consistent, accurate analysis
- **JSON output** makes parsing reliable
- **Iteration loop** mimics human research process (hypothesis → evidence → refine → repeat)
