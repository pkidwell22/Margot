# DRP3-004: Research Methodology & Search Strategy

## Overview

Implement structured search strategies and insight generation techniques that push agents beyond simple summarization toward genuine analysis and novel insights.

## Motivation

Without structured methodology, agents tend to:
- Search once and summarize results
- Accept claims without verification
- Miss contradictory evidence
- Produce shallow summaries instead of insights

This ticket implements research techniques used by professional researchers.

## Requirements

### 1. Search Strategy Templates

```python
class SearchStrategyManager:
    """
    Manages structured search strategies for different research phases.
    """
    
    STRATEGIES = {
        "definitional": {
            "purpose": "Understand basic concepts and terminology",
            "templates": [
                "{topic} definition",
                "{topic} explained",
                "what is {topic}",
                "{topic} overview introduction",
            ],
            "phase": 2,  # Broad Discovery
        },
        
        "evidential": {
            "purpose": "Find data, statistics, and research",
            "templates": [
                "{topic} research studies",
                "{topic} data statistics",
                "{topic} evidence findings",
                "{topic} empirical research",
                "{topic} case study",
            ],
            "phase": 3,  # Deep Dive
        },
        
        "critical": {
            "purpose": "Find counterarguments and criticism",
            "templates": [
                "{topic} criticism",
                "{topic} problems issues",
                "{topic} controversy debate",
                "arguments against {topic}",
                "{topic} failures",
                "{topic} skepticism",
                "why {topic} wrong",
            ],
            "phase": 4,  # Verification & Critique
            "required": True,  # At least one search from this category
        },
        
        "comparative": {
            "purpose": "Compare with alternatives",
            "templates": [
                "{topic} vs alternatives",
                "{topic} compared to",
                "{topic} pros cons",
                "{topic} advantages disadvantages",
            ],
            "phase": 3,  # Deep Dive
        },
        
        "temporal": {
            "purpose": "Understand historical evolution",
            "templates": [
                "{topic} history timeline",
                "{topic} evolution over time",
                "{topic} recent developments 2024 2025",
                "{topic} future predictions",
                "how {topic} changed",
            ],
            "phase": 3,  # Deep Dive
        },
        
        "expert": {
            "purpose": "Find authoritative sources",
            "templates": [
                "{topic} expert opinion",
                "{topic} academic research",
                "site:edu {topic}",
                "site:gov {topic}",
                "{topic} peer reviewed",
                "{topic} journal article",
            ],
            "phase": 3,  # Deep Dive
        },
        
        "stakeholder": {
            "purpose": "Understand different perspectives",
            "templates": [
                "{topic} {stakeholder_a} perspective",
                "{topic} {stakeholder_b} view",
                "{topic} industry view",
                "{topic} consumer perspective",
                "who benefits from {topic}",
                "who opposes {topic}",
            ],
            "phase": 3,  # Deep Dive
        },
        
        "entity_specific": {
            "purpose": "Deep dive on discovered entities",
            "templates": [
                "{entity_name}",
                "{entity_name} {topic}",
                "{entity_name} background",
                "{entity_name} involvement {topic}",
            ],
            "phase": 3,  # Deep Dive
            "dynamic": True,  # Generated based on discoveries
        },
    }
    
    def get_strategy_for_phase(self, phase: int) -> List[str]:
        """Get search strategies appropriate for a research phase."""
        return [
            name for name, config in self.STRATEGIES.items()
            if config["phase"] == phase
        ]
    
    def generate_queries(
        self,
        strategy_name: str,
        topic: str,
        entities: Optional[List[str]] = None,
        stakeholders: Optional[Tuple[str, str]] = None
    ) -> List[str]:
        """Generate specific search queries from a strategy."""
        strategy = self.STRATEGIES[strategy_name]
        queries = []
        
        for template in strategy["templates"]:
            query = template.format(
                topic=topic,
                entity_name=entities[0] if entities else "",
                stakeholder_a=stakeholders[0] if stakeholders else "supporters",
                stakeholder_b=stakeholders[1] if stakeholders else "critics",
            )
            queries.append(query)
        
        return queries
    
    def validate_search_coverage(
        self,
        searches_performed: List[SearchRecord]
    ) -> ValidationResult:
        """
        Validate that required search strategies were used.
        """
        strategies_used = set()
        criticism_search_found = False
        
        for search in searches_performed:
            strategies_used.add(search.strategy_type)
            if search.strategy_type == "critical":
                criticism_search_found = True
        
        issues = []
        if not criticism_search_found:
            issues.append("REQUIRED: At least one criticism/counterargument search")
        
        if len(strategies_used) < 3:
            issues.append("RECOMMENDED: Use at least 3 different search strategies")
        
        return ValidationResult(
            valid=len(issues) == 0,
            issues=issues,
            strategies_used=list(strategies_used)
        )
```

### 2. Insight Generation Techniques

```python
class InsightGenerator:
    """
    Techniques for generating novel insights beyond simple summarization.
    """
    
    TECHNIQUES = {
        "triangulation": {
            "description": "Verify claims from 3+ independent sources",
            "prompt": """
For each major claim, verify it appears in at least 3 independent sources.
If a claim only appears in one source, note it as "unverified" and search for confirmation.
If sources disagree, document the disagreement explicitly.
            """,
        },
        
        "contradiction_mining": {
            "description": "Actively look for disagreements",
            "prompt": """
Actively search for evidence that CONTRADICTS your initial findings.
Ask: "What would make this claim false?"
Search for: "{topic} criticism", "arguments against {topic}", "{topic} wrong"
Document any contradictions found, even if you ultimately disagree with them.
            """,
        },
        
        "gap_analysis": {
            "description": "Identify what's NOT being said",
            "prompt": """
After gathering information, ask:
- What questions remain unanswered?
- What data would be needed to fully answer this?
- What perspectives are missing from the sources?
- What assumptions are sources making without evidence?
Document these gaps explicitly in your report.
            """,
        },
        
        "implication_chains": {
            "description": "Follow logical consequences",
            "prompt": """
For each major finding, trace its implications:
- If X is true, what does that mean for Y?
- What would have to also be true if this is correct?
- What predictions follow from this?
These "second-order" insights are often more valuable than the facts themselves.
            """,
        },
        
        "temporal_analysis": {
            "description": "Track how things changed over time",
            "prompt": """
Examine how the situation has evolved:
- What changed and when?
- What triggered the changes?
- What patterns emerge over time?
- Is the current state stable or changing?
            """,
        },
        
        "stakeholder_mapping": {
            "description": "Identify who benefits and who loses",
            "prompt": """
Map the stakeholders involved:
- Who benefits if this is true/continues?
- Who loses or opposes it?
- What incentives might bias each source?
- Are there hidden stakeholders not being discussed?
            """,
        },
        
        "synthesis_beyond_sources": {
            "description": "Generate insights not explicitly stated",
            "prompt": """
After gathering all information, generate insights that:
- Connect dots between disparate sources
- Identify patterns the sources didn't explicitly note
- Draw conclusions from the combination of evidence
- Suggest hypotheses that would explain the findings
These are YOUR analytical contributions, not just summaries.
            """,
        },
    }
    
    def get_technique_prompts(self, techniques: List[str]) -> str:
        """Get combined prompt guidance for specified techniques."""
        prompts = []
        for technique in techniques:
            if technique in self.TECHNIQUES:
                prompts.append(f"### {technique.replace('_', ' ').title()}")
                prompts.append(self.TECHNIQUES[technique]["prompt"])
        return "\n\n".join(prompts)
    
    def get_all_technique_prompts(self) -> str:
        """Get prompt guidance for all techniques."""
        return self.get_technique_prompts(list(self.TECHNIQUES.keys()))
```

### 3. Source Quality Assessment

```python
class SourceAssessor:
    """
    Assess credibility and quality of sources.
    """
    
    CREDIBILITY_TIERS = {
        1: {
            "name": "Highest",
            "description": "Most reliable sources",
            "indicators": [
                "Peer-reviewed academic journals",
                "Government official sources (.gov)",
                "Primary documents and data",
                "Major wire services (Reuters, AP, AFP)",
                "Established newspapers of record (NYT, WSJ, BBC)",
            ],
            "domains": [".gov", ".edu", "reuters.com", "apnews.com", "bbc.com"],
        },
        2: {
            "name": "Good",
            "description": "Generally reliable with some caveats",
            "indicators": [
                "University sources without peer review",
                "Industry reports (Gartner, McKinsey, Forrester)",
                "Expert interviews and quotes",
                "Reputable trade publications",
                "Well-sourced investigative journalism",
            ],
            "domains": [".edu", "gartner.com", "mckinsey.com", "hbr.org"],
        },
        3: {
            "name": "Moderate",
            "description": "Useful but verify claims independently",
            "indicators": [
                "Wikipedia (check citations)",
                "Company press releases (factual but biased)",
                "Expert blogs with track record",
                "News aggregators",
                "Industry newsletters",
            ],
            "domains": ["wikipedia.org", "medium.com"],
        },
        4: {
            "name": "Low",
            "description": "Use with heavy verification",
            "indicators": [
                "Social media posts",
                "Anonymous sources",
                "Promotional content",
                "Outdated sources (>3 years for fast-moving topics)",
                "Sources with clear conflicts of interest",
                "User-generated content without editorial oversight",
            ],
            "domains": ["twitter.com", "reddit.com", "facebook.com"],
        },
    }
    
    def assess_source(self, url: str, content: str, topic: str) -> SourceAssessment:
        """
        Assess a source's credibility.
        """
        # Domain-based initial assessment
        domain = self._extract_domain(url)
        initial_tier = self._tier_from_domain(domain)
        
        # Content-based adjustments
        adjustments = []
        
        # Check for citations
        if self._has_citations(content):
            adjustments.append(("Has citations", -0.5))  # Lower tier = better
        
        # Check for date
        date = self._extract_date(content)
        if date and self._is_outdated(date, topic):
            adjustments.append(("Outdated content", +1))
        
        # Check for bias indicators
        if self._has_promotional_language(content):
            adjustments.append(("Promotional language", +0.5))
        
        # Calculate final tier
        final_tier = max(1, min(4, initial_tier + sum(adj[1] for adj in adjustments)))
        
        return SourceAssessment(
            url=url,
            domain=domain,
            initial_tier=initial_tier,
            final_tier=int(final_tier),
            adjustments=adjustments,
            rationale=self._generate_rationale(initial_tier, final_tier, adjustments)
        )
    
    def get_tier_description(self, tier: int) -> str:
        """Get description for a credibility tier."""
        return self.CREDIBILITY_TIERS[tier]["description"]
```

### 4. Research Phase Implementation

```python
class ResearchPhaseExecutor:
    """
    Executes each phase of the research methodology.
    """
    
    def __init__(
        self,
        agent: ResearcherAgent,
        search_manager: SearchStrategyManager,
        insight_generator: InsightGenerator,
        source_assessor: SourceAssessor
    ):
        self.agent = agent
        self.search_manager = search_manager
        self.insight_generator = insight_generator
        self.source_assessor = source_assessor
    
    async def execute_phase_1_scope(self, angle: AngleAssignment) -> ResearchScope:
        """
        Phase 1: Define research scope.
        No searches - just planning.
        """
        prompt = f"""
Given this research angle:

**Title**: {angle.title}
**Description**: {angle.description}
**Key Questions**: {angle.key_questions}

Define your research scope:
1. What specific questions will you answer?
2. What would "success" look like for this angle?
3. What types of sources are most relevant?
4. What search strategies will you prioritize?

Output as JSON:
{{
    "specific_questions": ["q1", "q2", "q3"],
    "success_criteria": "description of what good research looks like",
    "priority_source_types": ["academic", "news", "data", etc],
    "priority_strategies": ["evidential", "expert", etc]
}}
        """
        
        response = await self.agent.llm_call(prompt)
        return ResearchScope.parse(response)
    
    async def execute_phase_2_discovery(
        self,
        scope: ResearchScope,
        min_searches: int = 2,
        max_searches: int = 4
    ) -> DiscoveryResults:
        """
        Phase 2: Broad discovery.
        Cast wide net, identify key entities and terminology.
        """
        results = DiscoveryResults()
        searches_done = 0
        
        # Start with definitional searches
        definitional_queries = self.search_manager.generate_queries(
            "definitional",
            self.agent.angle.title
        )
        
        for query in definitional_queries[:2]:  # Max 2 definitional
            result = await self.agent.search(query, strategy_type="definitional")
            results.add_search_result(result)
            searches_done += 1
            
            # Extract entities for later deep dives
            entities = self._extract_entities(result)
            results.discovered_entities.extend(entities)
        
        # Add expert/evidential if budget allows
        if searches_done < max_searches:
            expert_query = self.search_manager.generate_queries(
                "expert",
                self.agent.angle.title
            )[0]
            result = await self.agent.search(expert_query, strategy_type="expert")
            results.add_search_result(result)
        
        return results
    
    async def execute_phase_3_deep_dive(
        self,
        scope: ResearchScope,
        discoveries: DiscoveryResults,
        min_searches: int = 2,
        max_searches: int = 5
    ) -> DeepDiveResults:
        """
        Phase 3: Deep dive on promising threads.
        Follow entities, find primary sources, cross-reference.
        """
        results = DeepDiveResults()
        
        # Search for specific entities discovered
        for entity in discoveries.discovered_entities[:2]:
            query = f"{entity} {self.agent.angle.title}"
            result = await self.agent.search(query, strategy_type="entity_specific")
            results.add_search_result(result)
        
        # Evidential searches for data
        evidential_queries = self.search_manager.generate_queries(
            "evidential",
            self.agent.angle.title
        )
        result = await self.agent.search(evidential_queries[0], strategy_type="evidential")
        results.add_search_result(result)
        
        # Temporal analysis if relevant
        if self._topic_has_temporal_aspect(self.agent.angle):
            temporal_query = self.search_manager.generate_queries(
                "temporal",
                self.agent.angle.title
            )[0]
            result = await self.agent.search(temporal_query, strategy_type="temporal")
            results.add_search_result(result)
        
        return results
    
    async def execute_phase_4_critique(
        self,
        findings_so_far: List[Finding],
        min_searches: int = 1,
        max_searches: int = 3
    ) -> CritiqueResults:
        """
        Phase 4: Verification and critique.
        REQUIRED: At least one criticism search.
        """
        results = CritiqueResults()
        
        # REQUIRED: Criticism search
        critical_queries = self.search_manager.generate_queries(
            "critical",
            self.agent.angle.title
        )
        result = await self.agent.search(critical_queries[0], strategy_type="critical")
        results.add_search_result(result)
        results.criticism_search_done = True
        
        # Verify specific claims if budget allows
        high_impact_claims = [f for f in findings_so_far if f.confidence == "high"]
        for claim in high_impact_claims[:2]:
            verification_query = f'"{claim.claim[:50]}" verify'
            result = await self.agent.search(verification_query, strategy_type="verification")
            results.add_search_result(result)
        
        return results
    
    async def execute_phase_5_synthesis(
        self,
        scope: ResearchScope,
        discovery: DiscoveryResults,
        deep_dive: DeepDiveResults,
        critique: CritiqueResults
    ) -> ResearchReport:
        """
        Phase 5: Synthesize findings into report.
        Apply insight generation techniques.
        """
        # Gather all sources and findings
        all_sources = (
            discovery.sources +
            deep_dive.sources +
            critique.sources
        )
        
        # Assess all sources
        assessed_sources = [
            self.source_assessor.assess_source(s.url, s.content, self.agent.angle.title)
            for s in all_sources
        ]
        
        # Generate insight prompts
        insight_prompts = self.insight_generator.get_all_technique_prompts()
        
        # Call LLM to synthesize
        synthesis_prompt = f"""
You have completed research on: {self.agent.angle.title}

## Research Scope
{scope.to_markdown()}

## Discovery Phase Findings
{discovery.to_markdown()}

## Deep Dive Findings
{deep_dive.to_markdown()}

## Critique & Verification
{critique.to_markdown()}

## Source Quality Assessment
{self._format_source_assessments(assessed_sources)}

## Insight Generation Guidelines
{insight_prompts}

Now synthesize everything into a final report following the required format.
Remember:
- Minimum 500 words, maximum 1500 words
- Rate your confidence in each finding
- Include contradictions and gaps
- Generate NOVEL insights, not just summaries
        """
        
        report_content = await self.agent.llm_call(synthesis_prompt)
        return self._parse_report(report_content, assessed_sources)
```

### 5. Enhanced System Prompt Additions

Add to researcher agent prompt:

```markdown
## Search Strategy Guidelines

Use varied search strategies across your research:

**Definitional** (Phase 2): "{topic} definition", "{topic} explained"
**Evidential** (Phase 3): "{topic} research studies", "{topic} data statistics"
**Critical** (Phase 4 - REQUIRED): "{topic} criticism", "arguments against {topic}"
**Temporal** (Phase 3): "{topic} history", "{topic} recent developments 2024"
**Expert** (Phase 3): "site:edu {topic}", "{topic} peer reviewed"
**Entity-specific** (Phase 3): "{discovered_person/org} {topic}"

## Insight Generation

Don't just summarize—generate insights:

1. **Triangulation**: Verify claims from 3+ sources
2. **Contradiction Mining**: Search for counterarguments
3. **Gap Analysis**: What questions remain unanswered?
4. **Implication Chains**: If X is true, what does that mean for Y?
5. **Stakeholder Mapping**: Who benefits? Who loses?
6. **Synthesis Beyond Sources**: What patterns connect these findings?

Your "Novel Insights" section should contain YOUR analytical contributions, not just what sources said.
```

## Files to Create/Modify

### New Files
- `margot-backend/app/services/deep_research/search_strategy.py`
- `margot-backend/app/services/deep_research/insight_generator.py`
- `margot-backend/app/services/deep_research/source_assessor.py`
- `margot-backend/app/services/deep_research/phase_executor.py`

### Modified Files
- `margot-backend/app/services/deep_research/researcher_agent.py` (integrate methodology)
- `margot-backend/prompts/deep_research_agent.txt` (add strategy guidance)

## Acceptance Criteria

- [ ] Search strategies cover 8 categories
- [ ] Criticism search is enforced (validation fails without it)
- [ ] Source credibility tiers (1-4) implemented
- [ ] All 7 insight generation techniques documented
- [ ] 5-phase execution implemented
- [ ] Reports demonstrate insight generation (not just summary)
- [ ] Search coverage validation works

## Testing

```python
# Test 1: Search strategy generation
manager = SearchStrategyManager()
queries = manager.generate_queries("critical", "quantum computing")
assert "quantum computing criticism" in queries
assert "arguments against quantum computing" in queries

# Test 2: Validation catches missing criticism
validation = manager.validate_search_coverage([
    SearchRecord(strategy_type="definitional", ...),
    SearchRecord(strategy_type="evidential", ...),
])
assert validation.valid == False
assert "criticism" in validation.issues[0].lower()

# Test 3: Source assessment
assessor = SourceAssessor()
assessment = assessor.assess_source(
    "https://nature.com/article/123",
    "peer-reviewed study...",
    "quantum computing"
)
assert assessment.final_tier in [1, 2]  # Academic source

# Test 4: Insight prompts included
generator = InsightGenerator()
prompts = generator.get_all_technique_prompts()
assert "triangulation" in prompts.lower()
assert "contradiction" in prompts.lower()
```

## Effort Estimate

**2 hours**
- Search strategy manager: 30 minutes
- Insight generator: 20 minutes
- Source assessor: 30 minutes
- Phase executor: 30 minutes
- Testing: 10 minutes

## Dependencies

- DRP3-002 (ResearcherAgent class)
- DRP3-003 (Read-only tools)

## Rollback Plan

If methodology proves too rigid, can simplify to basic search + summarize approach while keeping source assessment.
