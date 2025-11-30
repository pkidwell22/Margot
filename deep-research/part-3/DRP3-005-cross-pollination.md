# DRP3-005: Inter-Agent Cross-Pollination (Round 2)

## Overview

Implement the second round of research where each agent receives summaries of what the other three agents discovered, then performs 1-3 follow-up searches to explore connections, verify cross-cutting claims, and fill gaps that become apparent from combined knowledge.

## Motivation

Independent research produces four siloed reports. Cross-pollination enables:
- Discovery of connections between angles
- Verification of claims across different perspectives
- Identification of contradictions between agents
- Richer insights from combined knowledge

## Requirements

### 1. Summary Extraction

After Round 1 completes, Margot extracts concise summaries from each agent's findings:

```python
class SummaryExtractor:
    """
    Extract concise summaries from agent reports for cross-pollination.
    """
    
    MAX_SUMMARY_WORDS = 150
    
    async def extract_summary(
        self,
        report: ResearchReport,
        for_agents: List[int]  # Which agents will receive this
    ) -> AgentSummary:
        """
        Extract key findings summary for sharing with other agents.
        
        Args:
            report: Full research report from an agent
            for_agents: IDs of agents who will receive this summary
            
        Returns:
            Concise summary suitable for cross-reference prompts
        """
        prompt = f"""
Summarize this research report in {self.MAX_SUMMARY_WORDS} words or less.
Focus on:
- 2-3 key findings that other researchers should know
- Any surprising discoveries or contradictions found
- Important entities, people, or data points

Research Report:
{report.to_markdown()}

Output format:
**Key Findings:**
- Finding 1
- Finding 2
- Finding 3

**Notable:** [Any surprising discoveries]
        """
        
        summary_text = await self.llm_call(prompt)
        
        return AgentSummary(
            agent_id=report.agent_id,
            agent_model=report.agent_model,
            angle_title=report.angle_title,
            summary=summary_text,
            key_findings=[f.claim for f in report.findings[:3]],
            entities_mentioned=self._extract_entities(report),
            word_count=len(summary_text.split())
        )
    
    async def extract_all_summaries(
        self,
        reports: List[ResearchReport]
    ) -> Dict[int, AgentSummary]:
        """
        Extract summaries from all agent reports.
        """
        summaries = {}
        for report in reports:
            other_agents = [r.agent_id for r in reports if r.agent_id != report.agent_id]
            summary = await self.extract_summary(report, other_agents)
            summaries[report.agent_id] = summary
        
        return summaries


class AgentSummary(BaseModel):
    """Summary of one agent's findings for sharing with others."""
    agent_id: int
    agent_model: str
    angle_title: str
    summary: str
    key_findings: List[str]
    entities_mentioned: List[str]
    word_count: int
```

### 2. Cross-Reference Prompt Generation

```python
class CrossReferencePromptGenerator:
    """
    Generate prompts for Round 2 cross-reference research.
    """
    
    PROMPT_TEMPLATE = """
## Cross-Reference Research (Round 2)

You previously researched: **{own_angle}**

Other researchers have found the following:

---
{other_summaries}
---

Based on these findings from other researchers, perform 1-3 additional searches to:

1. **Verify/Challenge**: Are any of their claims relevant to your angle? Do your sources support or contradict them?

2. **Explore Connections**: What connections exist between your findings and theirs? Search for evidence linking your angle to their discoveries.

3. **Fill Gaps**: What questions arise from combining all findings? What wasn't covered that should be?

### Suggested Cross-Reference Searches

{suggested_searches}

### Output

After your additional searches, update your report with:

```markdown
## Connections to Other Angles

### Connection to {other_angle_1}
[How your research relates to their findings]
[Supporting/contradicting evidence found]

### Connection to {other_angle_2}
[...]

### Connection to {other_angle_3}
[...]

### Cross-Cutting Insights
[Insights that emerge from combining all four perspectives]
```
    """
    
    def generate_prompt(
        self,
        agent: ResearcherAgent,
        own_report: ResearchReport,
        other_summaries: Dict[int, AgentSummary]
    ) -> str:
        """
        Generate cross-reference prompt for an agent.
        """
        # Format other agents' summaries
        summaries_text = self._format_summaries(other_summaries, exclude=agent.agent_id)
        
        # Generate suggested searches based on other findings
        suggested = self._generate_suggested_searches(
            own_angle=own_report.angle_title,
            own_findings=own_report.findings,
            other_summaries=other_summaries
        )
        
        # Get other angle names
        other_angles = [s.angle_title for s in other_summaries.values() if s.agent_id != agent.agent_id]
        
        return self.PROMPT_TEMPLATE.format(
            own_angle=own_report.angle_title,
            other_summaries=summaries_text,
            suggested_searches=suggested,
            other_angle_1=other_angles[0] if len(other_angles) > 0 else "Other Angle 1",
            other_angle_2=other_angles[1] if len(other_angles) > 1 else "Other Angle 2",
            other_angle_3=other_angles[2] if len(other_angles) > 2 else "Other Angle 3",
        )
    
    def _format_summaries(
        self,
        summaries: Dict[int, AgentSummary],
        exclude: int
    ) -> str:
        """Format other agents' summaries for prompt."""
        lines = []
        for agent_id, summary in summaries.items():
            if agent_id == exclude:
                continue
            lines.append(f"### Agent {agent_id}: {summary.angle_title}")
            lines.append(f"*Model: {summary.agent_model}*\n")
            lines.append(summary.summary)
            lines.append("")
        return "\n".join(lines)
    
    def _generate_suggested_searches(
        self,
        own_angle: str,
        own_findings: List[Finding],
        other_summaries: Dict[int, AgentSummary]
    ) -> str:
        """Generate suggested cross-reference searches."""
        suggestions = []
        
        for summary in other_summaries.values():
            # Look for entities to search in context of own angle
            for entity in summary.entities_mentioned[:2]:
                suggestions.append(
                    f'- "{entity}" AND "{own_angle.split()[0]}" (verify connection)'
                )
            
            # Suggest searching for potential contradictions
            if summary.key_findings:
                key_claim = summary.key_findings[0][:50]
                suggestions.append(
                    f'- "{key_claim}" (verify from your angle\'s perspective)'
                )
        
        return "\n".join(suggestions[:6])  # Max 6 suggestions
```

### 3. Round 2 Executor

```python
class Round2Executor:
    """
    Execute Round 2 cross-pollination research.
    """
    
    def __init__(
        self,
        summary_extractor: SummaryExtractor,
        prompt_generator: CrossReferencePromptGenerator,
        config: Round2Config
    ):
        self.extractor = summary_extractor
        self.prompt_generator = prompt_generator
        self.config = config
    
    async def execute(
        self,
        agents: List[ResearcherAgent],
        round1_reports: List[ResearchReport]
    ) -> List[CrossReferenceResult]:
        """
        Execute Round 2 for all agents in parallel.
        
        Args:
            agents: All 4 researcher agents
            round1_reports: Reports from Round 1
            
        Returns:
            Cross-reference results for each agent
        """
        # Step 1: Extract summaries (sequential, uses Margot)
        logger.info("Round 2: Extracting summaries from all agents...")
        summaries = await self.extractor.extract_all_summaries(round1_reports)
        
        # Step 2: Generate cross-reference prompts
        prompts = {}
        for agent in agents:
            own_report = next(r for r in round1_reports if r.agent_id == agent.agent_id)
            prompts[agent.agent_id] = self.prompt_generator.generate_prompt(
                agent=agent,
                own_report=own_report,
                other_summaries=summaries
            )
        
        # Step 3: Execute Round 2 research in parallel
        logger.info("Round 2: Executing cross-reference research...")
        tasks = [
            self._execute_agent_round2(agent, prompts[agent.agent_id])
            for agent in agents
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle any failures
        cross_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Agent {agents[i].agent_id} Round 2 failed: {result}")
                cross_results.append(CrossReferenceResult(
                    agent_id=agents[i].agent_id,
                    success=False,
                    error=str(result)
                ))
            else:
                cross_results.append(result)
        
        return cross_results
    
    async def _execute_agent_round2(
        self,
        agent: ResearcherAgent,
        prompt: str
    ) -> CrossReferenceResult:
        """
        Execute Round 2 for a single agent.
        """
        start_time = time.time()
        
        # Perform 1-3 follow-up searches
        searches = []
        max_searches = self.config.max_searches  # 3
        
        # Let agent decide what to search based on prompt
        search_plan = await agent.llm_call(f"""
{prompt}

Based on the above, what 1-3 searches would be most valuable?
Output as JSON: {{"searches": ["query1", "query2", ...]}}
        """)
        
        planned_searches = self._parse_search_plan(search_plan)
        
        for query in planned_searches[:max_searches]:
            result = await agent.search(query, strategy_type="cross_reference")
            searches.append(result)
        
        # Generate cross-reference update
        update_prompt = f"""
{prompt}

You performed these additional searches:
{self._format_search_results(searches)}

Now generate the "Connections to Other Angles" section for your report.
        """
        
        connections_text = await agent.llm_call(update_prompt)
        connections = self._parse_connections(connections_text)
        
        execution_time = time.time() - start_time
        
        return CrossReferenceResult(
            agent_id=agent.agent_id,
            success=True,
            searches_performed=len(searches),
            connections=connections,
            execution_time=execution_time
        )


class CrossReferenceResult(BaseModel):
    """Result of Round 2 cross-reference research."""
    agent_id: int
    success: bool
    error: Optional[str] = None
    searches_performed: int = 0
    connections: List[CrossReference] = []
    execution_time: float = 0.0


class CrossReference(BaseModel):
    """A connection found to another agent's findings."""
    other_agent_id: int
    other_angle_title: str
    connection_type: str  # "supports", "contradicts", "extends", "questions"
    description: str
    evidence: Optional[str] = None
    search_query_used: Optional[str] = None
```

### 4. Report Merging

```python
class ReportMerger:
    """
    Merge Round 2 cross-reference results into final reports.
    """
    
    def merge(
        self,
        round1_report: ResearchReport,
        round2_result: CrossReferenceResult
    ) -> ResearchReport:
        """
        Merge cross-reference findings into the original report.
        """
        if not round2_result.success:
            # Keep original report if Round 2 failed
            round1_report.cross_references = []
            round1_report.round2_error = round2_result.error
            return round1_report
        
        # Add cross-references to report
        round1_report.cross_references = round2_result.connections
        round1_report.round2_searches = round2_result.searches_performed
        round1_report.total_searches = (
            round1_report.searches_performed + round2_result.searches_performed
        )
        
        # Update word count estimate
        connections_text = "\n".join([c.description for c in round2_result.connections])
        round1_report.word_count += len(connections_text.split())
        
        return round1_report
    
    def format_cross_references_section(
        self,
        connections: List[CrossReference]
    ) -> str:
        """
        Format cross-references for report display.
        """
        if not connections:
            return "No cross-references generated."
        
        sections = ["## Connections to Other Angles\n"]
        
        for conn in connections:
            sections.append(f"### Connection to {conn.other_angle_title}")
            sections.append(f"**Type**: {conn.connection_type.title()}")
            sections.append(f"\n{conn.description}\n")
            if conn.evidence:
                sections.append(f"**Supporting Evidence**: {conn.evidence}\n")
        
        return "\n".join(sections)
```

### 5. Configuration

```python
class Round2Config(BaseModel):
    """Configuration for Round 2 cross-pollination."""
    enabled: bool = True
    summary_max_words: int = 150
    max_searches: int = 3
    timeout_seconds: int = 30
    
    # What to do if Round 2 fails
    fail_strategy: str = "continue"  # "continue" or "abort"
    
    # Parallel execution
    parallel: bool = True


# Default config
ROUND_2_CONFIG = Round2Config(
    enabled=True,
    summary_max_words=150,
    max_searches=3,
    timeout_seconds=30,
    fail_strategy="continue",
    parallel=True
)
```

### 6. SSE Event Types for Round 2

```python
# New event types for Round 2 progress
ROUND_2_EVENTS = {
    "round2_started": {
        "description": "Round 2 cross-pollination starting",
        "fields": ["agent_count"]
    },
    "summaries_extracted": {
        "description": "Summaries extracted from Round 1 reports",
        "fields": ["summary_count", "total_words"]
    },
    "round2_agent_started": {
        "description": "Agent starting Round 2 research",
        "fields": ["agent_id", "agent_model", "angle_title"]
    },
    "round2_agent_search": {
        "description": "Agent performing cross-reference search",
        "fields": ["agent_id", "query", "search_number"]
    },
    "round2_agent_complete": {
        "description": "Agent completed Round 2",
        "fields": ["agent_id", "searches_performed", "connections_found", "execution_time"]
    },
    "round2_complete": {
        "description": "All Round 2 research complete",
        "fields": ["total_connections", "total_searches", "execution_time"]
    },
}
```

## Example Flow

**Query**: "Research the decline of the Roman Empire"

**Round 1 Summaries**:

| Agent | Angle | Summary |
|-------|-------|---------|
| Gemini | Primary Sources | "Ammianus Marcellinus emphasizes Adrianople (378 CE). Archaeological evidence shows gradual urban decline. Primary sources often biased toward military explanations." |
| MiniMax | Economic | "Currency debasement began 270 CE, 100+ years before major collapses. Tax burden shifted to fewer citizens. Trade networks disrupted by 400 CE." |
| GLM | Military | "Foederati system created Germanic military dependency. Adrianople was pivotal. Army barbarization accelerated after 378 CE." |
| DeepSeek | Cultural | "Christianity absorbed administrative functions. Educated elite shifted from government to church. Religious conflict diverted resources." |

**Round 2 Cross-Reference Searches**:

| Agent | Cross-Reference Searches |
|-------|--------------------------|
| Gemini | "Ammianus Marcellinus economic conditions", "primary sources currency debasement" |
| MiniMax | "economic cost foederati vs legions", "currency debasement Adrianople" |
| GLM | "Christianity military recruitment", "church administrative takeover military" |
| DeepSeek | "Adrianople church response", "economic factors Christianity spread" |

**Resulting Connections**:

- Gemini → MiniMax: "Ammianus does mention currency issues briefly, suggesting economic stress was known but underemphasized by military-focused historians"
- MiniMax → GLM: "Hiring foederati was indeed cheaper than traditional legions, explaining the economic logic behind army barbarization"
- GLM → DeepSeek: "Church offered alternative career path for educated Romans, potentially drawing talent from military leadership"
- DeepSeek → Gemini: "Primary sources show church councils responding to Adrianople by emphasizing divine providence over military solutions"

## Files to Create/Modify

### New Files
- `margot-backend/app/services/deep_research/cross_pollination.py`
- `margot-backend/app/services/deep_research/summary_extractor.py`
- `margot-backend/app/services/deep_research/report_merger.py`

### Modified Files
- `margot-backend/app/services/deep_research/config.py` (add Round2Config)
- `margot-backend/app/services/deep_research/researcher_agent.py` (add cross_reference method)
- `margot-backend/app/models/deep_research.py` (add CrossReference models)

## Acceptance Criteria

- [ ] Summaries extracted from Round 1 reports (≤150 words each)
- [ ] Cross-reference prompts generated with other agents' summaries
- [ ] Each agent performs 1-3 follow-up searches
- [ ] Connections identified and categorized (supports/contradicts/extends/questions)
- [ ] Reports merged with "Connections to Other Angles" section
- [ ] SSE events emitted for Round 2 progress
- [ ] Round 2 runs in parallel across all agents
- [ ] Graceful handling of Round 2 failures (continue with original reports)

## Testing

```python
# Test 1: Summary extraction
extractor = SummaryExtractor()
summary = await extractor.extract_summary(mock_report, [2, 3, 4])
assert summary.word_count <= 150
assert len(summary.key_findings) >= 2

# Test 2: Cross-reference prompt generation
generator = CrossReferencePromptGenerator()
prompt = generator.generate_prompt(agent, report, summaries)
assert "Other researchers have found" in prompt
assert summaries[2].angle_title in prompt  # Other agent's angle mentioned

# Test 3: Round 2 execution
executor = Round2Executor(extractor, generator, config)
results = await executor.execute(agents, round1_reports)
assert len(results) == 4
for result in results:
    assert result.searches_performed >= 1
    assert result.searches_performed <= 3

# Test 4: Report merging
merger = ReportMerger()
final_report = merger.merge(round1_report, round2_result)
assert final_report.cross_references is not None
assert final_report.total_searches > final_report.searches_performed

# Test 5: Timeout handling
config = Round2Config(timeout_seconds=1)  # Very short
executor = Round2Executor(extractor, generator, config)
# Should not hang, should return with error or partial results
```

## Performance Targets

| Metric | Target |
|--------|--------|
| Summary extraction (total) | < 5 seconds |
| Round 2 per agent | < 30 seconds |
| Round 2 total (parallel) | < 35 seconds |
| Additional searches per agent | 1-3 |
| Connections found per agent | 2-4 |

## Effort Estimate

**2.5 hours**
- Summary extractor: 30 minutes
- Cross-reference prompt generator: 30 minutes
- Round 2 executor: 45 minutes
- Report merger: 20 minutes
- SSE events: 15 minutes
- Testing: 30 minutes

## Dependencies

- DRP3-002 (ResearcherAgent)
- DRP3-004 (Research methodology)

## Rollback Plan

Set `Round2Config.enabled = False` to skip Round 2 and use only Round 1 reports.
