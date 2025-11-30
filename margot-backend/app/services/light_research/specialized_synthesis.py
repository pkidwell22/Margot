"""
Grok Synthesis - Deep Research Part 2

Synthesizes research from all four specialized agents into a
final comprehensive report using Grok 4.1 Fast (FREE, 2M context).

Process:
1. Build knowledge graph from entities
2. Merge and deduplicate facts
3. Resolve/highlight contradictions
4. Generate comprehensive report with citations
"""

import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List, Dict, Any

from app.services.llm_service import get_llm_service
from app.services.light_research.config import SYNTHESIS_MODEL
from app.services.light_research.specialized_orchestrator import OrchestrationResult
from app.services.light_research.knowledge_graph import KnowledgeGraph
from app.models.research import (
    SpecializedResearchReport,
    SpecializedSource,
    SpecializedFact,
    SpecializedEntity,
    SpecializedAgentType,
)

logger = logging.getLogger(__name__)


SYNTHESIS_SYSTEM_PROMPT = """You are a research synthesis expert. Your job is to combine research from multiple specialized agents into a comprehensive, well-cited report.

## Your Task
Analyze the findings from four specialized research agents and create a unified research report:
1. **Explorer**: Found broad sources and key entities (diverse discovery)
2. **Analyst**: Verified facts and assessed credibility (fact-checking)
3. **Synthesizer**: Identified patterns and contradictions (pattern recognition)
4. **Specialist**: Provided technical depth and expert sources (domain expertise)

## Report Structure

Generate a JSON report with this structure:
{
  "summary": "2-3 paragraph executive summary of key findings",
  "sections": [
    {
      "title": "Section Title",
      "content": "Section content with inline citations like [1] or [2,3]",
      "key_facts": ["Fact 1 [1]", "Fact 2 [2]"]
    }
  ],
  "contradictions": [
    {
      "topic": "What the disagreement is about",
      "positions": ["Position A with source [1]", "Position B with source [2]"],
      "assessment": "Your assessment of the disagreement"
    }
  ],
  "gaps": ["Important question that couldn't be answered"],
  "confidence_assessment": "Overall confidence in findings (high/medium/low)",
  "methodology_note": "Brief note on research methodology"
}

## Citation Rules
- EVERY factual claim must have an inline citation [N]
- Citations reference the source list by index
- Multiple sources: [1,2,3]
- If a fact lacks a source, don't include it
- Note when experts disagree on something

## Guidelines
- Synthesize, don't just concatenate
- Highlight contradictions - they're valuable
- Note confidence levels
- Preserve technical accuracy from Specialist
- Use credibility assessments from Analyst
- Surface patterns found by Synthesizer
- Keep the Explorer's breadth

## Important
- Output ONLY valid JSON (no markdown code blocks)
- Every claim needs a citation
- Don't hide disagreements - highlight them
- Note what couldn't be verified
"""


@dataclass
class SynthesisResult:
    """Result of the Grok synthesis phase"""
    report: SpecializedResearchReport
    knowledge_graph: KnowledgeGraph
    execution_time: float


class ResearchSynthesizer:
    """
    Synthesizes research from all four specialized agents into final report.

    Uses Grok 4.1 Fast for synthesis (FREE, 2M context) to combine:
    - Explorer's broad discoveries
    - Analyst's verified facts
    - Synthesizer's patterns
    - Specialist's expert insights
    """

    def __init__(self):
        self.llm_service = get_llm_service()
        self.model = SYNTHESIS_MODEL

    async def synthesize(
        self,
        orchestration_result: OrchestrationResult,
    ) -> SynthesisResult:
        """
        Synthesize all agent findings into final report.

        Args:
            orchestration_result: Combined results from parallel orchestration

        Returns:
            SynthesisResult with report and knowledge graph
        """
        start_time = time.time()

        logger.info(f"[SYNTHESIS] Starting synthesis for research {orchestration_result.research_id}")
        logger.info(
            f"[SYNTHESIS] Input: {len(orchestration_result.all_sources)} sources, "
            f"{len(orchestration_result.all_facts)} facts, "
            f"{len(orchestration_result.all_entities)} entities"
        )

        # Build knowledge graph from entities and facts
        knowledge_graph = self._build_knowledge_graph(orchestration_result)

        # Prepare context for LLM
        synthesis_context = self._prepare_synthesis_context(orchestration_result)

        # Generate report via Grok
        report_data = await self._generate_report(
            query=orchestration_result.query,
            context=synthesis_context,
            sources=orchestration_result.all_sources,
        )

        # Create final report
        execution_time = time.time() - start_time + orchestration_result.total_time

        # Process contradictions - convert dicts to strings if needed
        raw_contradictions = report_data.get("contradictions", orchestration_result.contradictions)
        contradictions_list = self._normalize_contradictions(raw_contradictions)

        report = SpecializedResearchReport(
            id=orchestration_result.research_id,
            query=orchestration_result.query,
            summary=report_data.get("summary", ""),
            sections=report_data.get("sections", []),
            sources=orchestration_result.all_sources,
            facts=orchestration_result.all_facts,
            entities=orchestration_result.all_entities,
            contradictions=contradictions_list,
            gaps=report_data.get("gaps", orchestration_result.gaps),
            created_at=datetime.utcnow(),
            execution_time_seconds=execution_time,
            agent_outputs={
                ar.agent_type.value: ar.output
                for ar in orchestration_result.agent_results
                if ar.output
            },
        )

        logger.info(
            f"[SYNTHESIS] Complete: {len(report.sections)} sections, "
            f"{len(report.sources)} sources, {execution_time:.1f}s total"
        )

        return SynthesisResult(
            report=report,
            knowledge_graph=knowledge_graph,
            execution_time=time.time() - start_time,
        )

    def _build_knowledge_graph(
        self,
        result: OrchestrationResult,
    ) -> KnowledgeGraph:
        """
        Build knowledge graph from discovered entities and facts.

        Creates nodes for entities and infers relationships
        from co-occurring entities in facts.
        """
        kg = KnowledgeGraph()

        # Add all entities as nodes
        for entity in result.all_entities:
            kg.add_node(
                name=entity.name,
                entity_type=entity.type.value if hasattr(entity.type, 'value') else str(entity.type),
                description=entity.description,
            )

        # Infer relationships from co-occurring entities in facts
        kg.infer_relationships_from_facts(result.all_facts)

        logger.info(f"[SYNTHESIS] Built knowledge graph: {kg.node_count} nodes, {kg.edge_count} edges")

        return kg

    def _prepare_synthesis_context(
        self,
        result: OrchestrationResult,
    ) -> str:
        """
        Prepare context string for synthesis LLM.

        Organizes all agent findings into structured format
        for Grok to synthesize.
        """
        sections = []

        # Add each agent's findings
        for agent_result in result.agent_results:
            if agent_result.output:
                output = agent_result.output
                agent_name = agent_result.agent_type.value.upper()

                section = f"""
## {agent_name} AGENT FINDINGS
Status: {"SUCCESS" if agent_result.success else "PARTIAL"}
Execution Time: {agent_result.execution_time:.1f}s

### Summary
{output.summary}

### Facts Found ({len(output.facts)})
{self._format_facts(output.facts)}

### Sources ({len(output.sources)})
{self._format_sources(output.sources)}

### Entities ({len(output.entities)})
{self._format_entities(output.entities)}

### Gaps Identified
{chr(10).join(f"- {g}" for g in output.gaps) if output.gaps else "None identified"}

### Contradictions Found
{chr(10).join(f"- {c}" for c in output.contradictions) if output.contradictions else "None identified"}
"""
                sections.append(section)

        return "\n\n---\n\n".join(sections)

    def _format_facts(self, facts: List[SpecializedFact], limit: int = 20) -> str:
        """Format facts for synthesis context"""
        if not facts:
            return "No facts extracted"

        lines = []
        for i, fact in enumerate(facts[:limit]):
            sources = ", ".join(fact.sources[:3]) if fact.sources else "No source"
            lines.append(
                f"{i+1}. {fact.claim}\n"
                f"   Confidence: {fact.confidence:.2f} | Sources: {sources}"
            )

        return "\n".join(lines)

    def _format_sources(self, sources: List[SpecializedSource], limit: int = 15) -> str:
        """Format sources for synthesis context"""
        if not sources:
            return "No sources found"

        lines = []
        for i, source in enumerate(sources[:limit]):
            cred = source.credibility.value if hasattr(source.credibility, 'value') else str(source.credibility)
            lines.append(f"[{i+1}] {source.title} ({cred}) - {source.url}")

        return "\n".join(lines)

    def _format_entities(self, entities: List[SpecializedEntity], limit: int = 15) -> str:
        """Format entities for synthesis context"""
        if not entities:
            return "No entities identified"

        lines = []
        for entity in entities[:limit]:
            entity_type = entity.type.value if hasattr(entity.type, 'value') else str(entity.type)
            lines.append(f"- {entity.name} ({entity_type}): {entity.description}")

        return "\n".join(lines)

    def _normalize_contradictions(self, contradictions: List[Any]) -> List[str]:
        """
        Normalize contradictions to List[str].

        Grok may return contradictions as dicts with topic/positions/assessment,
        but Pydantic model expects List[str]. This converts dict format to readable strings.
        """
        if not contradictions:
            return []

        result = []
        for item in contradictions:
            if isinstance(item, str):
                result.append(item)
            elif isinstance(item, dict):
                # Convert structured contradiction to readable string
                topic = item.get("topic", "Unknown topic")
                positions = item.get("positions", [])
                assessment = item.get("assessment", "")

                # Build readable string
                parts = [f"**{topic}**"]
                if positions:
                    for i, pos in enumerate(positions, 1):
                        parts.append(f"Position {i}: {pos}")
                if assessment:
                    parts.append(f"Assessment: {assessment}")

                result.append(" | ".join(parts))
            else:
                # Fallback - convert to string
                result.append(str(item))

        return result

    async def _generate_report(
        self,
        query: str,
        context: str,
        sources: List[SpecializedSource],
    ) -> Dict[str, Any]:
        """
        Generate final report using Grok.

        Returns structured report data as dictionary.
        """
        # Build source reference list for citations
        source_list = "\n".join(
            f"[{i+1}] {s.title} - {s.url} ({s.credibility.value if hasattr(s.credibility, 'value') else s.credibility})"
            for i, s in enumerate(sources[:50])  # Limit sources
        )

        user_prompt = f"""## Research Query
{query}

## Agent Findings
{context}

## Available Sources for Citation
{source_list}

## Instructions
Create a comprehensive research report synthesizing all agent findings.
- Use inline citations [N] referencing the source numbers above
- Highlight any contradictions between sources
- Note gaps in the research
- Maintain technical accuracy
- Output ONLY valid JSON in the format specified in your system prompt
"""

        messages = [
            {"role": "system", "content": SYNTHESIS_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]

        try:
            response = await self.llm_service.get_completion(
                messages=messages,
                model=self.model,
                temperature=0.4,
                max_tokens=4000,
            )

            content = response.get("content", "")

            # Parse JSON response
            return self._parse_report_json(content)

        except Exception as e:
            logger.error(f"[SYNTHESIS] Failed to generate report: {e}")
            # Return minimal report structure
            return self._fallback_report(query, context)

    def _parse_report_json(self, content: str) -> Dict[str, Any]:
        """Parse JSON report from LLM response"""
        try:
            # Handle potential markdown wrapping
            json_str = content.strip()

            if "```json" in json_str:
                json_str = json_str.split("```json")[1].split("```")[0]
            elif "```" in json_str:
                json_str = json_str.split("```")[1].split("```")[0]

            return json.loads(json_str.strip())

        except json.JSONDecodeError as e:
            logger.error(f"[SYNTHESIS] Failed to parse report JSON: {e}")
            return self._fallback_report("", content)

    def _fallback_report(self, query: str, context: str) -> Dict[str, Any]:
        """Generate fallback report when synthesis fails"""
        return {
            "summary": "Research synthesis encountered a formatting error. Raw findings are available below.",
            "sections": [
                {
                    "title": "Research Findings",
                    "content": context[:5000] if context else "No findings available.",
                    "key_facts": []
                }
            ],
            "contradictions": [],
            "gaps": ["Report generation encountered errors"],
            "confidence_assessment": "low",
            "methodology_note": "Automated multi-agent research synthesis (fallback mode)"
        }


async def synthesize_research(
    orchestration_result: OrchestrationResult,
) -> SpecializedResearchReport:
    """
    Convenience function to synthesize research.

    Args:
        orchestration_result: Results from parallel orchestration

    Returns:
        Final SpecializedResearchReport
    """
    synthesizer = ResearchSynthesizer()
    result = await synthesizer.synthesize(orchestration_result)
    return result.report


async def run_full_research(
    query: str,
    user_id: str,
    connection_id: Optional[str] = None,
) -> SynthesisResult:
    """
    Run the complete Part 2 research pipeline.

    1. Parallel orchestration of 4 specialized agents
    2. Grok synthesis into final report
    3. Knowledge graph generation

    Args:
        query: Research query
        user_id: User ID
        connection_id: Optional Google Cloud connection ID

    Returns:
        SynthesisResult with report and knowledge graph
    """
    from app.services.light_research.specialized_orchestrator import run_research_parallel

    # Run parallel research
    orchestration_result = await run_research_parallel(
        query=query,
        user_id=user_id,
        connection_id=connection_id,
    )

    # Synthesize into final report
    synthesizer = ResearchSynthesizer()
    return await synthesizer.synthesize(orchestration_result)
