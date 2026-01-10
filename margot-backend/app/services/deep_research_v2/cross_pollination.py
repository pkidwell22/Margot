"""
Deep Research V2 - Cross-Pollination (Round 2)

Implements the second round of research where each agent receives summaries
of what other agents discovered, then performs follow-up searches to explore
connections, verify cross-cutting claims, and fill gaps.
"""

import asyncio
import json
import logging
import time
from typing import Dict, List, Optional, Any, Callable, Awaitable
from pydantic import BaseModel, Field

from app.services.deep_research_v2.models import (
    ResearchReport,
    AgentSummary,
    Finding,
    CrossReference,
    SearchType,
)
from app.services.deep_research_v2.summary_extractor import SummaryExtractor
from app.services.deep_research_v2.worker_service import (
    get_worker_service,
    AgentDigest,
    WORKER_CONFIG,
)

logger = logging.getLogger(__name__)


# =============================================================================
# CONFIGURATION
# =============================================================================

class Round2Config(BaseModel):
    """Configuration for Round 2 cross-pollination."""
    enabled: bool = True
    summary_max_words: int = 150
    max_searches: int = 3
    timeout_seconds: int = 30

    # What to do if Round 2 fails: "continue" uses Round 1 report, "abort" raises error
    fail_strategy: str = "continue"

    # Parallel execution
    parallel: bool = True


# Default configuration
ROUND_2_CONFIG = Round2Config(
    enabled=True,
    summary_max_words=150,
    max_searches=3,
    timeout_seconds=30,
    fail_strategy="continue",
    parallel=True,
)


# =============================================================================
# RESULT MODELS
# =============================================================================

class CrossReferenceResult(BaseModel):
    """Result of Round 2 cross-reference research."""
    agent_id: int
    success: bool
    error: Optional[str] = None
    searches_performed: int = 0
    connections: List[CrossReference] = Field(default_factory=list)
    connections_text: str = ""  # Raw markdown from agent
    execution_time: float = 0.0


# =============================================================================
# CROSS-REFERENCE PROMPT GENERATOR
# =============================================================================

class CrossReferencePromptGenerator:
    """
    Generate prompts for Round 2 cross-reference research.
    """

    PROMPT_TEMPLATE = """## Cross-Reference Research (Round 2)

You previously researched: **{own_angle}**

Your key findings were:
{own_findings}

---

## Other Researchers' Findings

{other_summaries}

---

## Your Task

Based on these findings from other researchers, perform 1-3 additional searches to:

1. **Verify/Challenge**: Are any of their claims relevant to your angle? Do your sources support or contradict them?

2. **Explore Connections**: What connections exist between your findings and theirs? Search for evidence linking your angle to their discoveries.

3. **Fill Gaps**: What questions arise from combining all findings? What wasn't covered that should be?

### Suggested Cross-Reference Searches

{suggested_searches}

### Output Format

After your additional searches, generate a "Connections to Other Angles" section:

```markdown
## Connections to Other Angles

### Connection to {other_angle_1}
**Type**: [supports/contradicts/extends/questions]
[How your research relates to their findings]
[Supporting/contradicting evidence found]

### Connection to {other_angle_2}
**Type**: [supports/contradicts/extends/questions]
[...]

### Connection to {other_angle_3}
**Type**: [supports/contradicts/extends/questions]
[...]

### Cross-Cutting Insights
[Insights that emerge from combining all four perspectives]
```

Begin by deciding what searches to perform, then execute them, then provide your connections analysis.
"""

    def generate_prompt(
        self,
        agent_id: int,
        own_report: ResearchReport,
        other_summaries: Dict[int, AgentSummary]
    ) -> str:
        """
        Generate cross-reference prompt for an agent.

        Args:
            agent_id: The agent's ID
            own_report: The agent's Round 1 report
            other_summaries: Summaries from other agents

        Returns:
            Complete prompt for Round 2 research
        """
        # Format own findings
        own_findings = self._format_own_findings(own_report)

        # Format other agents' summaries
        summaries_text = self._format_summaries(other_summaries, exclude=agent_id)

        # Generate suggested searches based on other findings
        suggested = self._generate_suggested_searches(
            own_angle=own_report.angle_title,
            own_findings=own_report.findings,
            other_summaries=other_summaries,
            exclude=agent_id,
        )

        # Get other angle names
        other_angles = [
            s.angle_title for s in other_summaries.values()
            if s.agent_id != agent_id
        ]

        return self.PROMPT_TEMPLATE.format(
            own_angle=own_report.angle_title,
            own_findings=own_findings,
            other_summaries=summaries_text,
            suggested_searches=suggested,
            other_angle_1=other_angles[0] if len(other_angles) > 0 else "Other Angle 1",
            other_angle_2=other_angles[1] if len(other_angles) > 1 else "Other Angle 2",
            other_angle_3=other_angles[2] if len(other_angles) > 2 else "Other Angle 3",
        )

    def _format_own_findings(self, report: ResearchReport) -> str:
        """Format the agent's own findings for reference."""
        if not report.findings:
            return "- " + (report.executive_summary[:200] if report.executive_summary else "No findings recorded")

        lines = []
        for finding in report.findings[:4]:
            lines.append(f"- {finding.claim}")
        return "\n".join(lines)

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
            lines.append("")

            if summary.key_findings:
                lines.append("**Key Findings:**")
                for finding in summary.key_findings[:3]:
                    lines.append(f"- {finding}")
            lines.append("")

        return "\n".join(lines)

    def _generate_suggested_searches(
        self,
        own_angle: str,
        own_findings: List[Finding],
        other_summaries: Dict[int, AgentSummary],
        exclude: int
    ) -> str:
        """Generate suggested cross-reference searches."""
        suggestions = []
        own_angle_keyword = own_angle.split()[0] if own_angle else "topic"

        for agent_id, summary in other_summaries.items():
            if agent_id == exclude:
                continue

            # Suggest searches connecting their angle to ours
            other_keyword = summary.angle_title.split()[0] if summary.angle_title else "topic"
            suggestions.append(
                f'- "{own_angle_keyword}" AND "{other_keyword}" (explore connection)'
            )

            # Suggest verifying their key findings
            if summary.key_findings:
                key_claim = summary.key_findings[0][:40]
                suggestions.append(
                    f'- "{key_claim}" (verify from your perspective)'
                )

        return "\n".join(suggestions[:6])  # Max 6 suggestions


# =============================================================================
# ROUND 2 EXECUTOR
# =============================================================================

class Round2Executor:
    """
    Execute Round 2 cross-pollination research.
    """

    def __init__(
        self,
        config: Round2Config = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ):
        """
        Initialize the Round 2 executor.

        Args:
            config: Round 2 configuration
            emit_event: Optional callback for SSE events
        """
        self.config = config or ROUND_2_CONFIG
        self.emit_event = emit_event
        self.prompt_generator = CrossReferencePromptGenerator()

        logger.info(
            f"[ROUND2] Initialized with max_searches={self.config.max_searches}, "
            f"timeout={self.config.timeout_seconds}s"
        )

        # Worker for report compression (optional)
        self.worker = None
        if WORKER_CONFIG.enabled:
            self.worker = get_worker_service()
            logger.info("[ROUND2] Worker compression enabled for peer digests")

    async def prepare_worker_digests(
        self,
        round1_reports: List[ResearchReport],
    ) -> Dict[int, AgentDigest]:
        """
        Compress Round 1 reports into digests using the worker service.

        This reduces token costs by 60-80% for cross-pollination by sending
        compressed digests instead of full reports.

        Args:
            round1_reports: Reports from Round 1

        Returns:
            Dict mapping agent_id to AgentDigest
        """
        if not self.worker:
            logger.info("[ROUND2] Worker not available, skipping digest compression")
            return {}

        logger.info(f"[ROUND2] Compressing {len(round1_reports)} reports with worker")

        # Prepare report data for batch compression
        report_data = [
            {
                "agent_id": r.agent_id,
                "angle": r.angle_title,
                "report": r.raw_report,
            }
            for r in round1_reports
        ]

        # Compress all reports in parallel
        digests = await self.worker.compress_agent_reports_batch(report_data)

        # Build dict mapping agent_id to digest
        digest_map = {}
        for digest in digests:
            if isinstance(digest, AgentDigest):
                digest_map[digest.agent_id] = digest

        # Log compression metrics
        metrics = self.worker.get_metrics()
        logger.info(
            f"[ROUND2] Worker digest compression: "
            f"{len(digest_map)} digests, "
            f"{metrics['compression_ratio']:.1%} size ratio"
        )

        return digest_map

    async def execute(
        self,
        agents: List[Any],  # List[ResearcherAgent]
        round1_reports: List[ResearchReport],
        summaries: Dict[int, AgentSummary],
    ) -> List[CrossReferenceResult]:
        """
        Execute Round 2 for all agents.

        Args:
            agents: All 4 researcher agents
            round1_reports: Reports from Round 1
            summaries: Extracted summaries from Round 1

        Returns:
            Cross-reference results for each agent
        """
        if not self.config.enabled:
            logger.info("[ROUND2] Disabled, skipping")
            return [
                CrossReferenceResult(agent_id=a.agent_id, success=False, error="Round 2 disabled")
                for a in agents
            ]

        logger.info(f"[ROUND2] Starting for {len(agents)} agents")

        # Emit start event
        if self.emit_event:
            await self.emit_event({
                "type": "deep_v2_round2_started",
                "agent_count": len(agents),
            })

        # Generate prompts for each agent
        prompts = {}
        for agent in agents:
            own_report = next(
                (r for r in round1_reports if r.agent_id == agent.agent_id),
                None
            )
            if own_report:
                prompts[agent.agent_id] = self.prompt_generator.generate_prompt(
                    agent_id=agent.agent_id,
                    own_report=own_report,
                    other_summaries=summaries,
                )

        # Execute Round 2 in parallel or sequential
        start_time = time.time()

        if self.config.parallel:
            tasks = [
                self._execute_agent_round2(agent, prompts.get(agent.agent_id, ""))
                for agent in agents
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)
        else:
            results = []
            for agent in agents:
                result = await self._execute_agent_round2(
                    agent, prompts.get(agent.agent_id, "")
                )
                results.append(result)

        # Process results
        cross_results = []
        total_connections = 0
        total_searches = 0

        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"[ROUND2] Agent {agents[i].agent_id} failed: {result}")
                cross_results.append(CrossReferenceResult(
                    agent_id=agents[i].agent_id,
                    success=False,
                    error=str(result),
                ))
            else:
                cross_results.append(result)
                total_connections += len(result.connections)
                total_searches += result.searches_performed

        execution_time = time.time() - start_time

        # Emit complete event
        if self.emit_event:
            await self.emit_event({
                "type": "deep_v2_round2_complete",
                "total_connections": total_connections,
                "total_searches": total_searches,
                "execution_time": execution_time,
            })

        logger.info(
            f"[ROUND2] Complete: {total_connections} connections, "
            f"{total_searches} searches in {execution_time:.1f}s"
        )

        return cross_results

    async def _execute_agent_round2(
        self,
        agent: Any,  # ResearcherAgent
        prompt: str
    ) -> CrossReferenceResult:
        """
        Execute Round 2 for a single agent.
        """
        start_time = time.time()

        # Emit agent start event
        if self.emit_event:
            await self.emit_event({
                "type": "deep_v2_round2_agent_started",
                "agent_id": agent.agent_id,
                "model": agent.config.model,
                "angle_title": agent.angle.title,
            })

        try:
            # Use the agent's cross_reference method
            connections = await asyncio.wait_for(
                agent.cross_reference_with_prompt(prompt),
                timeout=self.config.timeout_seconds,
            )

            execution_time = time.time() - start_time

            # Emit complete event
            if self.emit_event:
                await self.emit_event({
                    "type": "deep_v2_round2_agent_complete",
                    "agent_id": agent.agent_id,
                    "searches_performed": len(agent.searches_performed) - agent._round1_search_count,
                    "connections_found": len(connections),
                    "execution_time": execution_time,
                })

            return CrossReferenceResult(
                agent_id=agent.agent_id,
                success=True,
                searches_performed=max(0, len(agent.searches_performed) - getattr(agent, '_round1_search_count', 0)),
                connections=connections,
                execution_time=execution_time,
            )

        except asyncio.TimeoutError:
            logger.warning(f"[ROUND2] Agent {agent.agent_id} timed out")
            return CrossReferenceResult(
                agent_id=agent.agent_id,
                success=False,
                error="Timeout",
                execution_time=self.config.timeout_seconds,
            )

        except Exception as e:
            logger.error(f"[ROUND2] Agent {agent.agent_id} error: {e}")
            return CrossReferenceResult(
                agent_id=agent.agent_id,
                success=False,
                error=str(e),
                execution_time=time.time() - start_time,
            )


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

def get_round2_executor(
    config: Round2Config = None,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> Round2Executor:
    """Create a new Round2Executor instance."""
    return Round2Executor(config=config, emit_event=emit_event)


def get_prompt_generator() -> CrossReferencePromptGenerator:
    """Create a new CrossReferencePromptGenerator instance."""
    return CrossReferencePromptGenerator()
