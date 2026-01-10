# DRP3-007: Final Synthesis Enhancement

## Overview

Enhance Margot's final synthesis capabilities to produce a high-quality unified report that identifies consensus, disagreements, cross-cutting insights, and actionable conclusions from the four independent research reports.

## Motivation

The final synthesis is what the user ultimately sees and acts on. It needs to be:
- More than just concatenation of reports
- Identify patterns across all four angles
- Highlight agreements and conflicts
- Generate novel insights from combined knowledge
- Be actionable and well-structured

## Requirements

### 1. Synthesis Prompt Template

```python
SYNTHESIS_PROMPT = """
# Final Research Synthesis

You are Margot, synthesizing findings from 4 independent researchers who investigated different angles of:

**Original Query**: "{original_query}"

{clarification_context}

## Research Angles Investigated

{angles_summary}

## Individual Research Reports

{reports_content}

---

## Your Synthesis Task

Create a comprehensive synthesis that provides MORE value than the individual reports combined.

### 1. Executive Summary (100-150 words)
Start with the most important takeaways. What would you tell someone who has 30 seconds?

### 2. Consensus Points
What do multiple researchers agree on? Look for:
- Claims supported by 2+ agents
- Converging evidence from different methodologies
- Shared conclusions despite different angles

For each consensus point:
- State the finding
- Note which agents support it
- Assess overall confidence (Strong/Moderate/Tentative)

### 3. Key Disagreements & Tensions
Where do findings conflict? This is VALUABLE information. Look for:
- Direct contradictions between agents
- Different interpretations of the same evidence
- Methodological disagreements
- Findings that create tension with each other

For each disagreement:
- State the conflict clearly
- Present both/all sides fairly
- Assess which seems more credible and why (or note if unclear)

### 4. Cross-Cutting Insights
What emerges from combining all perspectives that NO single agent identified?
- Patterns visible only when comparing across angles
- Connections between seemingly unrelated findings
- The "big picture" that individual angles miss

This section should contain YOUR unique analytical contribution.

### 5. Confidence Assessment
Overall, how confident should we be in these findings?
- What's well-established?
- What's tentative or uncertain?
- What are the key assumptions underlying the research?

### 6. Remaining Questions
What would benefit from further investigation?
- Gaps that all agents encountered
- New questions raised by the research
- Areas where evidence is insufficient

### 7. Actionable Conclusions
If applicable, what should the user DO with this information?
- Clear recommendations
- Next steps
- Decisions this research supports

---

## Output Format

Structure your synthesis as a well-formatted document using these exact headers:

# Research Synthesis: {topic_title}

## Executive Summary
[100-150 words]

## Consensus Findings
### Finding 1: [Statement]
**Confidence**: Strong/Moderate/Tentative
**Supporting Agents**: Agent 1 (Primary Sources), Agent 3 (Military)
[Brief evidence summary]

### Finding 2: [Statement]
...

## Disagreements & Tensions
### Tension 1: [Brief label]
**Agent X says**: [Position]
**Agent Y says**: [Contrasting position]
**Assessment**: [Your evaluation]

## Cross-Cutting Insights
[Your unique analytical contributions that emerge from combining perspectives]

## Confidence Assessment
[Overall reliability evaluation]

## Remaining Questions
- Question 1
- Question 2
- Question 3

## Actionable Conclusions
[If applicable]

---

## Guidelines

- **Be direct**: Start sentences with the point, not preamble
- **Be specific**: Use data, names, dates when available
- **Be honest**: Acknowledge uncertainty and limitations
- **Be useful**: Focus on what helps the user
- **Cite agents**: Reference which agent(s) support claims
- **Add value**: Don't just repeat—synthesize

Word count: 800-1200 words
"""
```

### 2. Synthesis Service

```python
class SynthesisService:
    """
    Generates final synthesis from multiple research reports.
    """
    
    def __init__(
        self,
        llm_service: LLMService,
        config: SynthesisConfig
    ):
        self.llm = llm_service
        self.config = config
    
    async def generate_synthesis(
        self,
        original_query: str,
        clarifications: Dict[str, Any],
        angles: List[AngleAssignment],
        reports: List[ResearchReport]
    ) -> SynthesisResult:
        """
        Generate comprehensive synthesis from all research reports.
        """
        # Pre-process reports for synthesis
        preprocessed = self._preprocess_reports(reports)
        
        # Identify consensus and disagreements
        analysis = self._analyze_cross_report(reports)
        
        # Build prompt
        prompt = self._build_synthesis_prompt(
            original_query=original_query,
            clarifications=clarifications,
            angles=angles,
            reports=reports,
            analysis=analysis
        )
        
        # Generate synthesis
        synthesis_text = await self.llm.get_completion(
            model=self.config.model,  # Grok 4.1 Fast
            messages=[{"role": "user", "content": prompt}],
            temperature=0.5,
            max_tokens=2500
        )
        
        # Parse and validate
        result = self._parse_synthesis(synthesis_text)
        result.word_count = len(synthesis_text.split())
        result.generation_time = time.time() - start_time
        
        return result
    
    def _preprocess_reports(
        self,
        reports: List[ResearchReport]
    ) -> Dict[str, Any]:
        """
        Extract and organize key elements from reports.
        """
        return {
            "all_findings": [
                {"agent": r.agent_id, "finding": f}
                for r in reports
                for f in r.findings
            ],
            "all_sources": [
                {"agent": r.agent_id, "source": s}
                for r in reports
                for s in r.sources
            ],
            "all_contradictions": [
                {"agent": r.agent_id, "contradiction": c}
                for r in reports
                for c in r.contradictions
            ],
            "all_gaps": [
                {"agent": r.agent_id, "gap": g}
                for r in reports
                for g in r.information_gaps
            ],
            "cross_references": [
                cr for r in reports
                for cr in (r.cross_references or [])
            ]
        }
    
    def _analyze_cross_report(
        self,
        reports: List[ResearchReport]
    ) -> CrossReportAnalysis:
        """
        Identify consensus and disagreements across reports.
        """
        # Extract all claims
        all_claims = []
        for report in reports:
            for finding in report.findings:
                all_claims.append({
                    "agent_id": report.agent_id,
                    "claim": finding.claim,
                    "confidence": finding.confidence,
                    "evidence": finding.evidence
                })
        
        # Find similar claims (potential consensus)
        consensus_candidates = self._find_similar_claims(all_claims)
        
        # Find conflicting claims
        conflicts = self._find_conflicting_claims(all_claims)
        
        # Analyze cross-references for additional patterns
        cross_ref_patterns = self._analyze_cross_references(reports)
        
        return CrossReportAnalysis(
            consensus_candidates=consensus_candidates,
            conflicts=conflicts,
            cross_ref_patterns=cross_ref_patterns,
            total_claims=len(all_claims),
            total_sources=sum(len(r.sources) for r in reports)
        )
    
    def _find_similar_claims(
        self,
        claims: List[Dict]
    ) -> List[ConsensusClaim]:
        """
        Find claims that multiple agents support.
        Uses simple keyword overlap for now.
        """
        # Group by key terms
        term_to_claims = defaultdict(list)
        for claim in claims:
            # Extract key terms (simplified)
            terms = set(claim["claim"].lower().split())
            # Remove common words
            terms = terms - {"the", "a", "an", "is", "was", "were", "be", "been", "have", "has", "had", "that", "this", "which"}
            
            for term in terms:
                if len(term) > 4:  # Only meaningful terms
                    term_to_claims[term].append(claim)
        
        # Find terms with claims from multiple agents
        consensus = []
        seen_pairs = set()
        
        for term, related_claims in term_to_claims.items():
            agents = set(c["agent_id"] for c in related_claims)
            if len(agents) >= 2:
                pair = frozenset(agents)
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    consensus.append(ConsensusClaim(
                        term=term,
                        supporting_agents=list(agents),
                        claims=[c["claim"] for c in related_claims]
                    ))
        
        return consensus[:10]  # Top 10 consensus candidates
    
    def _find_conflicting_claims(
        self,
        claims: List[Dict]
    ) -> List[ConflictingClaims]:
        """
        Find claims that appear to conflict.
        """
        conflicts = []
        
        # Look for negation patterns
        for i, claim1 in enumerate(claims):
            for claim2 in claims[i+1:]:
                if claim1["agent_id"] != claim2["agent_id"]:
                    if self._claims_conflict(claim1["claim"], claim2["claim"]):
                        conflicts.append(ConflictingClaims(
                            agent_1=claim1["agent_id"],
                            claim_1=claim1["claim"],
                            agent_2=claim2["agent_id"],
                            claim_2=claim2["claim"]
                        ))
        
        return conflicts[:5]  # Top 5 conflicts
    
    def _claims_conflict(self, claim1: str, claim2: str) -> bool:
        """
        Heuristic check if claims conflict.
        """
        c1, c2 = claim1.lower(), claim2.lower()
        
        # Check for negation patterns
        negations = ["not", "didn't", "doesn't", "wasn't", "weren't", "no ", "never", "false"]
        
        # If one has negation and they share key terms, might conflict
        c1_negated = any(neg in c1 for neg in negations)
        c2_negated = any(neg in c2 for neg in negations)
        
        if c1_negated != c2_negated:
            # One negated, one not - check term overlap
            terms1 = set(c1.split()) - {"the", "a", "not", "no"}
            terms2 = set(c2.split()) - {"the", "a", "not", "no"}
            overlap = len(terms1 & terms2)
            if overlap >= 3:
                return True
        
        return False
    
    def _build_synthesis_prompt(
        self,
        original_query: str,
        clarifications: Dict[str, Any],
        angles: List[AngleAssignment],
        reports: List[ResearchReport],
        analysis: CrossReportAnalysis
    ) -> str:
        """
        Build the full synthesis prompt.
        """
        # Format clarification context
        clarification_context = ""
        if clarifications:
            clarification_context = f"""
**Clarifications provided by user**:
{json.dumps(clarifications, indent=2)}
            """
        
        # Format angles summary
        angles_summary = "\n".join([
            f"- **Agent {a.angle_id}** ({a.assigned_agent}): {a.title}\n  {a.description}"
            for a in angles
        ])
        
        # Format reports
        reports_content = "\n\n---\n\n".join([
            f"## Agent {r.agent_id}: {r.angle_title}\n\n{r.to_markdown()}"
            for r in reports
        ])
        
        # Add analysis hints
        analysis_hints = f"""
## Pre-Analysis Notes

**Potential Consensus Areas** (claims from multiple agents):
{self._format_consensus(analysis.consensus_candidates)}

**Potential Conflicts** (claims that may disagree):
{self._format_conflicts(analysis.conflicts)}

These are hints to guide your synthesis—verify and expand on them.
        """
        
        return SYNTHESIS_PROMPT.format(
            original_query=original_query,
            clarification_context=clarification_context,
            angles_summary=angles_summary,
            reports_content=reports_content,
            topic_title=self._generate_topic_title(original_query)
        ) + analysis_hints


class SynthesisResult(BaseModel):
    """Result of synthesis generation."""
    synthesis_text: str
    executive_summary: str
    consensus_findings: List[Dict]
    disagreements: List[Dict]
    cross_cutting_insights: List[str]
    remaining_questions: List[str]
    actionable_conclusions: List[str]
    word_count: int
    generation_time: float


class CrossReportAnalysis(BaseModel):
    """Analysis of patterns across reports."""
    consensus_candidates: List[ConsensusClaim]
    conflicts: List[ConflictingClaims]
    cross_ref_patterns: List[str]
    total_claims: int
    total_sources: int


class ConsensusClaim(BaseModel):
    """A claim supported by multiple agents."""
    term: str
    supporting_agents: List[int]
    claims: List[str]


class ConflictingClaims(BaseModel):
    """Claims that appear to conflict."""
    agent_1: int
    claim_1: str
    agent_2: int
    claim_2: str
```

### 3. Enhanced Output Format

The synthesis should produce a document structured like:

```markdown
# Research Synthesis: [Topic Title]

## Executive Summary

[100-150 words capturing the key takeaways]

---

## Consensus Findings

### 1. [Finding Statement]

**Confidence**: Strong
**Supporting Evidence**:
- Agent 1 (Primary Sources): Found X in historical records
- Agent 2 (Economic): Data confirms Y
- Agent 4 (Cultural): Independent corroboration via Z

[2-3 sentence synthesis of the evidence]

### 2. [Finding Statement]

**Confidence**: Moderate
**Supporting Evidence**:
- Agent 2 (Economic): [Evidence]
- Agent 3 (Military): [Evidence]

[Synthesis]

---

## Disagreements & Tensions

### Economic vs. Military Causation

**The Economic View (Agent 2)**:
Economic factors preceded military failures by decades. Currency debasement and tax burden shifted before major military defeats.

**The Military View (Agent 3)**:
Military failures were the proximate cause. Economic issues were symptoms, not causes.

**Assessment**: Both may be correct—economic stress weakened military capacity, while military failures accelerated economic decline. The causal relationship is likely bidirectional rather than unidirectional.

---

## Cross-Cutting Insights

These insights emerge from combining all four research angles:

1. **The Interconnected Collapse**: What initially appears as separate military, economic, and cultural failures was actually a single interconnected system failure. Economic weakness led to military shortcuts (foederati), which created loyalty issues, while cultural shifts (Christianity) redirected elite talent away from both military and economic leadership.

2. **The 100-Year Lag**: Economic indicators preceded other failures by approximately 100 years, suggesting economic health may be the leading indicator for civilizational stability.

3. **The Alternative Institution**: The Christian church didn't just benefit from Rome's decline—it provided an alternative institutional structure that absorbed functions the empire could no longer perform.

---

## Confidence Assessment

**High Confidence**:
- Basic chronology of events
- Economic data (currency debasement figures)
- Major military defeats (dates and outcomes)

**Moderate Confidence**:
- Causal relationships between factors
- Relative importance of different factors
- Speed and nature of decline

**Lower Confidence**:
- Counterfactual scenarios
- Exact mechanisms of causation
- Comparisons to modern parallels

**Key Limitations**:
- Primary sources are limited and often biased
- Archaeological evidence is incomplete
- Much analysis is retrospective interpretation

---

## Remaining Questions

1. What role did climate change play in agricultural productivity and subsequent economic/military capacity?
2. How did regional variation affect the decline (Western vs. Eastern Empire)?
3. What specific policy decisions accelerated vs. delayed the decline?
4. How did the experience of common people differ from elite accounts?

---

## Actionable Conclusions

For the original research question, this synthesis suggests:

1. **Monocausal explanations are insufficient**: Any explanation focusing on a single factor (military, economic, cultural, or political) misses the interconnected nature of the decline.

2. **Economic indicators may be leading signals**: If drawing parallels to modern institutions, economic health metrics may provide early warning of broader institutional stress.

3. **Alternative institutions matter**: Understanding what institutions are emerging to absorb functions of declining institutions may be as important as understanding the decline itself.

---

*This synthesis was generated from research by 4 independent AI researchers examining primary sources, economic data, military history, and cultural transformation. Total sources consulted: 47. Total execution time: 2m 34s.*
```

## Files to Create/Modify

### New Files
- `margot-backend/app/services/deep_research/synthesis_service.py`
- `margot-backend/prompts/deep_research_synthesis.txt`

### Modified Files
- `margot-backend/app/services/deep_research/orchestrator.py` (use SynthesisService)
- `margot-backend/app/models/deep_research.py` (add synthesis models)

## Acceptance Criteria

- [ ] Synthesis prompt produces structured output
- [ ] Consensus points identified from multiple agents
- [ ] Disagreements clearly articulated with assessment
- [ ] Cross-cutting insights go beyond individual reports
- [ ] Confidence levels assessed honestly
- [ ] Remaining questions identified
- [ ] Actionable conclusions when applicable
- [ ] Word count: 800-1200 words
- [ ] All required sections present

## Testing

```python
# Test 1: Synthesis has all sections
result = await synthesis_service.generate_synthesis(
    query, clarifications, angles, reports
)
assert "Executive Summary" in result.synthesis_text
assert "Consensus" in result.synthesis_text
assert "Disagreements" in result.synthesis_text
assert "Cross-Cutting" in result.synthesis_text

# Test 2: Word count in range
assert 800 <= result.word_count <= 1200

# Test 3: Consensus identification
assert len(result.consensus_findings) >= 1

# Test 4: Cross-report analysis
analysis = synthesis_service._analyze_cross_report(reports)
assert analysis.total_claims > 0
assert analysis.total_sources > 0
```

## Effort Estimate

**1.5 hours**
- Synthesis prompt refinement: 30 minutes
- SynthesisService implementation: 30 minutes
- Cross-report analysis: 20 minutes
- Testing: 10 minutes

## Dependencies

- DRP3-006 (Orchestration flow)

## Rollback Plan

If synthesis quality is poor, can fall back to simple concatenation of reports with basic header.
