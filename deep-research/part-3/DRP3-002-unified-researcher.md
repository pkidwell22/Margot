# DRP3-002: Unified Researcher Agent

## Overview

Replace the four specialized agents (Explorer, Analyst, Synthesizer, Specialist) with a single unified "Researcher" agent class that can be instantiated with any of the 4 models. Each instance performs complete, independent research on its assigned angle.

## Motivation

Part 2's specialized agents had fixed roles (discovery, verification, etc.). Part 3 needs each agent to perform ALL research tasks independently on their assigned angle, producing a complete report.

## Requirements

### 1. Researcher Agent Class

```python
class ResearcherAgent:
    """
    Independent researcher that performs complete research on an assigned angle.
    
    Each instance:
    - Receives an angle assignment from Margot
    - Performs 5-12 searches following structured methodology
    - Produces a complete 500-1500 word report
    - Tracks sources with credibility ratings
    """
    
    def __init__(
        self,
        agent_id: int,  # 1-4
        model: str,  # e.g., "google/gemini-2.5-flash"
        angle: AngleAssignment,
        tools: List[Tool],  # Read-only tool set
        config: ResearchConfig
    ):
        self.agent_id = agent_id
        self.model = model
        self.angle = angle
        self.tools = tools
        self.config = config
        
        # Research state
        self.searches_performed: List[SearchRecord] = []
        self.sources_found: List[Source] = []
        self.findings: List[Finding] = []
        self.report: Optional[ResearchReport] = None
    
    async def research(self) -> ResearchReport:
        """Execute full research methodology and produce report."""
        pass
    
    async def cross_reference(
        self, 
        other_summaries: List[AgentSummary]
    ) -> CrossReferenceUpdate:
        """Round 2: Research connections to other agents' findings."""
        pass
```

### 2. Research Methodology Implementation

Each agent follows a 5-phase research process:

```python
class ResearchMethodology:
    """
    Structured research process for each agent.
    """
    
    async def execute(self, agent: ResearcherAgent) -> ResearchReport:
        # Phase 1: Scope Definition
        scope = await self._define_scope(agent.angle)
        
        # Phase 2: Broad Discovery (2-4 searches)
        discovery_results = await self._broad_discovery(
            angle=agent.angle,
            scope=scope,
            min_searches=2,
            max_searches=4
        )
        
        # Phase 3: Deep Dive (2-5 searches)
        deep_results = await self._deep_dive(
            discoveries=discovery_results,
            angle=agent.angle,
            min_searches=2,
            max_searches=5
        )
        
        # Phase 4: Verification & Critique (1-3 searches)
        # At least 1 MUST be criticism/counterargument search
        critique_results = await self._verify_and_critique(
            findings=deep_results,
            require_criticism=True,
            min_searches=1,
            max_searches=3
        )
        
        # Phase 5: Synthesis
        report = await self._synthesize_report(
            scope=scope,
            discovery=discovery_results,
            deep_dive=deep_results,
            critique=critique_results,
            min_words=500,
            max_words=1500
        )
        
        return report
```

### 3. System Prompt for Researchers

```markdown
# Independent Research Agent

You are a research agent assigned to investigate a specific angle of a larger research question.

## Your Assignment

**Angle**: {angle_title}
**Description**: {angle_description}
**Key Questions to Answer**:
{key_questions}

## Research Methodology

You MUST follow this structured process:

### Phase 1: Scope Definition
Before searching, clearly define:
- What specific questions will you answer?
- What would "success" look like for this angle?
- What types of sources are most relevant?

### Phase 2: Broad Discovery (2-4 searches)
Cast a wide net:
- Use varied search queries
- Identify key entities, people, organizations
- Note terminology for refined searches
- Don't go deep yet—map the landscape

### Phase 3: Deep Dive (2-5 searches)
Follow promising threads:
- Search for specific entities discovered
- Find primary sources when possible
- Look for data and statistics
- Cross-reference claims across sources

### Phase 4: Verification & Critique (1-3 searches)
**REQUIRED: At least ONE search must look for criticism or counterarguments**
- Search for "[topic] criticism" or "arguments against [topic]"
- Assess source credibility
- Look for contradicting evidence
- Identify information gaps

### Phase 5: Synthesis
Produce your report following the required format.

## Search Requirements

- **Minimum**: 5 searches
- **Maximum**: 12 searches
- **Required**: At least 1 criticism/counterargument search
- **Quality over quantity**: Make each search count

## Source Credibility Tiers

You MUST rate each source:

**Tier 1 (Highest)**: Peer-reviewed journals, .gov sources, primary documents, Reuters/AP/BBC
**Tier 2 (Good)**: .edu sources, industry reports (Gartner, McKinsey), expert interviews
**Tier 3 (Moderate)**: Wikipedia (verify citations), company press releases, expert blogs
**Tier 4 (Use cautiously)**: Social media, anonymous sources, promotional content, outdated (>3 years)

## Report Format

Your report MUST follow this structure:

```markdown
# {Angle Title}: {Your Report Title}

## Executive Summary
[2-3 sentences capturing the key finding for this angle]

## Key Questions Investigated
- Question 1
- Question 2
- Question 3

## Findings

### Finding 1: [Clear statement]
**Evidence**: [Sources and data supporting this]
**Confidence**: High/Medium/Low
**Implications**: [What this means]

### Finding 2: [Clear statement]
[Same structure]

### Finding 3: [Clear statement]
[Same structure]

## Contradictions & Debates
- [Point of disagreement A with sources on each side]
- [Unresolved question B]

## Information Gaps
- [What couldn't be determined]
- [What would need more research]

## Novel Insights
- [Connections or implications not explicitly stated in sources]
- [Your "reading between the lines" observations]

## Sources
[List each source with credibility tier]
1. [Source name/title] - Tier X - [Brief relevance note]
2. ...
```

## Word Count

- **Minimum**: 500 words
- **Maximum**: 1,500 words
- Be comprehensive but focused. Every sentence should add value.

## Important Notes

- Stay focused on YOUR assigned angle—don't try to cover everything
- Be honest about confidence levels and gaps
- Prioritize quality sources over quantity
- If you find something that contradicts common belief, highlight it
- Your goal is INSIGHT, not just summary
```

### 4. Model Configuration

```python
RESEARCHER_MODELS = {
    1: {
        "model": "google/gemini-2.5-flash",
        "name": "Gemini",
        "provider": "Google",
        "cost_per_1k": 0.0,  # FREE
        "strengths": ["Fast", "Broad coverage", "Google ecosystem"],
        "max_tokens": 8192,
        "temperature": 0.7,
    },
    2: {
        "model": "minimax/minimax-m2",
        "name": "MiniMax",
        "provider": "MiniMax",
        "cost_per_1k": 0.003,
        "strengths": ["Strong reasoning", "230B MoE", "Deep analysis"],
        "max_tokens": 8192,
        "temperature": 0.7,
    },
    3: {
        "model": "zhipu-ai/glm-4.6",
        "name": "GLM",
        "provider": "Zhipu AI",
        "cost_per_1k": 0.005,  # TBD
        "strengths": ["Chinese AI perspective", "Different training data"],
        "max_tokens": 8192,
        "temperature": 0.7,
    },
    4: {
        "model": "deepseek/deepseek-v3.2-exp",
        "name": "DeepSeek",
        "provider": "DeepSeek",
        "cost_per_1k": 0.005,
        "strengths": ["Latest experimental", "Strong technical depth"],
        "max_tokens": 8192,
        "temperature": 0.7,
    },
}
```

### 5. Data Models

```python
class SearchRecord(BaseModel):
    """Record of a search performed."""
    query: str
    search_type: str  # "broad", "deep", "criticism", "verification"
    phase: int  # 1-4
    results_count: int
    useful_results: int
    timestamp: datetime

class Source(BaseModel):
    """A source discovered during research."""
    url: str
    title: str
    snippet: str
    credibility_tier: int  # 1-4
    credibility_rationale: str
    source_type: str  # "academic", "news", "government", "corporate", "blog", "social"
    date_published: Optional[str]
    relevance_score: float  # 0-1

class Finding(BaseModel):
    """A finding extracted from research."""
    claim: str
    evidence: str
    confidence: str  # "high", "medium", "low"
    implications: str
    supporting_sources: List[str]  # URLs

class ResearchReport(BaseModel):
    """Complete research report from an agent."""
    agent_id: int
    agent_model: str
    angle_title: str
    angle_description: str
    
    executive_summary: str
    key_questions: List[str]
    findings: List[Finding]
    contradictions: List[str]
    information_gaps: List[str]
    novel_insights: List[str]
    sources: List[Source]
    
    word_count: int
    searches_performed: int
    execution_time_seconds: float
    
    # Added in Round 2
    cross_references: Optional[List[CrossReference]] = None

class CrossReference(BaseModel):
    """Connection to another agent's findings."""
    other_agent_id: int
    connection_type: str  # "supports", "contradicts", "extends", "questions"
    description: str
    additional_evidence: Optional[str]
```

## Files to Create/Modify

### New Files
- `margot-backend/app/services/deep_research/researcher_agent.py`
- `margot-backend/app/services/deep_research/research_methodology.py`
- `margot-backend/prompts/deep_research_agent.txt`

### Modified Files
- `margot-backend/app/services/deep_research/config.py` (add model configs)
- `margot-backend/app/models/deep_research.py` (add new data models)

### Removed/Deprecated Files
- `margot-backend/app/services/deep_research/explorer.py` (deprecated)
- `margot-backend/app/services/deep_research/analyst.py` (deprecated)
- `margot-backend/app/services/deep_research/synthesizer.py` (deprecated)
- `margot-backend/app/services/deep_research/specialist.py` (deprecated)

## Acceptance Criteria

- [ ] ResearcherAgent class created with full methodology
- [ ] Agent can be instantiated with any of the 4 models
- [ ] Performs 5-12 searches following 5-phase methodology
- [ ] At least 1 search is criticism/counterargument
- [ ] Sources rated with credibility tiers
- [ ] Report follows required format (500-1500 words)
- [ ] All data models created and validated
- [ ] Old specialized agents deprecated

## Testing

```python
# Test 1: Agent completes research
agent = ResearcherAgent(
    agent_id=1,
    model="google/gemini-2.5-flash",
    angle=test_angle,
    tools=read_only_tools,
    config=research_config
)
report = await agent.research()
assert report.word_count >= 500
assert report.word_count <= 1500
assert report.searches_performed >= 5

# Test 2: Criticism search performed
search_types = [s.search_type for s in agent.searches_performed]
assert "criticism" in search_types

# Test 3: Sources have credibility ratings
for source in report.sources:
    assert source.credibility_tier in [1, 2, 3, 4]
    assert len(source.credibility_rationale) > 0

# Test 4: Report has required sections
assert len(report.findings) >= 2
assert len(report.sources) >= 5
```

## Effort Estimate

**2.5 hours**
- ResearcherAgent class: 45 minutes
- Research methodology implementation: 45 minutes
- System prompt writing: 30 minutes
- Data models: 20 minutes
- Testing: 30 minutes

## Dependencies

- DRP3-001 (AngleAssignment model)

## Rollback Plan

Keep old specialized agents in `deprecated/` folder. Can revert by pointing orchestrator to old agents.
