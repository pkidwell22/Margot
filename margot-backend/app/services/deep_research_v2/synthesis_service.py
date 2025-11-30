"""
Deep Research V2 - Synthesis Service

Generates final synthesis from multiple research reports, identifying
consensus, disagreements, cross-cutting insights, and actionable conclusions.
"""

import json
import logging
import os
import re
import time
from collections import defaultdict
from typing import Dict, List, Optional, Any, Callable, Awaitable
from pydantic import BaseModel, Field

from app.services.llm_service import get_llm_service
from app.services.deep_research_v2.config import SYNTHESIS_MODEL
from app.services.deep_research_v2.models import (
    AngleAssignment,
    ResearchReport,
    Finding,
)

logger = logging.getLogger(__name__)


# =============================================================================
# MODELS
# =============================================================================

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


class CrossReportAnalysis(BaseModel):
    """Analysis of patterns across reports."""
    consensus_candidates: List[ConsensusClaim] = Field(default_factory=list)
    conflicts: List[ConflictingClaims] = Field(default_factory=list)
    cross_ref_patterns: List[str] = Field(default_factory=list)
    total_claims: int = 0
    total_sources: int = 0


class SynthesisResult(BaseModel):
    """Result of synthesis generation."""
    synthesis_text: str
    executive_summary: str = ""
    consensus_findings: List[Dict[str, Any]] = Field(default_factory=list)
    disagreements: List[Dict[str, Any]] = Field(default_factory=list)
    cross_cutting_insights: List[str] = Field(default_factory=list)
    remaining_questions: List[str] = Field(default_factory=list)
    actionable_conclusions: List[str] = Field(default_factory=list)
    word_count: int = 0
    generation_time: float = 0.0


class SynthesisConfig(BaseModel):
    """Configuration for synthesis generation."""
    model: str = SYNTHESIS_MODEL
    temperature: float = 0.5
    max_tokens: int = 4096
    min_word_count: int = 800
    max_word_count: int = 1200


# Default configuration
DEFAULT_SYNTHESIS_CONFIG = SynthesisConfig()


# =============================================================================
# SYNTHESIS SERVICE
# =============================================================================

class SynthesisService:
    """
    Generates final synthesis from multiple research reports.

    Identifies consensus, disagreements, cross-cutting insights,
    and produces a comprehensive unified report.
    """

    # Common words to exclude from analysis
    STOP_WORDS = {
        "the", "a", "an", "is", "was", "were", "be", "been", "have", "has",
        "had", "that", "this", "which", "with", "from", "for", "and", "or",
        "but", "not", "are", "in", "on", "at", "to", "of", "it", "its",
        "by", "as", "can", "will", "would", "could", "should", "may", "might"
    }

    def __init__(
        self,
        config: Optional[SynthesisConfig] = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ):
        """
        Initialize the synthesis service.

        Args:
            config: Synthesis configuration
            emit_event: Optional callback for SSE events
        """
        self.config = config or DEFAULT_SYNTHESIS_CONFIG
        self.emit_event = emit_event
        self.llm = get_llm_service()
        self.prompt_template = self._load_prompt_template()

        logger.info(f"[SYNTHESIS] Initialized with model: {self.config.model}")

    def _load_prompt_template(self) -> str:
        """Load the synthesis prompt template."""
        try:
            prompt_path = os.path.join(
                os.path.dirname(__file__),
                "../../../prompts/deep_research_synthesis.txt"
            )
            prompt_path = os.path.normpath(prompt_path)

            with open(prompt_path, "r") as f:
                return f.read()
        except FileNotFoundError:
            logger.warning("[SYNTHESIS] Prompt template not found, using inline")
            return self._get_inline_prompt()

    def _get_inline_prompt(self) -> str:
        """Fallback inline prompt."""
        return """# Research Synthesis

Synthesize findings from 4 researchers investigating: "{original_query}"

{clarification_context}

## Angles: {angles_summary}

## Reports: {reports_content}

Create synthesis with:
1. Executive Summary (100-150 words)
2. Consensus Findings (what multiple agents agree on)
3. Disagreements & Tensions
4. Cross-Cutting Insights
5. Confidence Assessment
6. Remaining Questions
7. Actionable Conclusions

Word count: 800-1200 words
"""

    async def generate_synthesis(
        self,
        original_query: str,
        angles: List[AngleAssignment],
        reports: List[ResearchReport],
        clarifications: Optional[Dict[str, Any]] = None,
    ) -> SynthesisResult:
        """
        Generate comprehensive synthesis from all research reports.

        Args:
            original_query: The original research query
            angles: The research angles
            reports: All research reports
            clarifications: Optional user clarifications

        Returns:
            SynthesisResult with structured synthesis
        """
        start_time = time.time()

        logger.info(
            f"[SYNTHESIS] Generating synthesis from {len(reports)} reports"
        )

        # Pre-process reports
        preprocessed = self._preprocess_reports(reports)

        # Analyze cross-report patterns
        analysis = self._analyze_cross_report(reports)

        logger.info(
            f"[SYNTHESIS] Analysis: {len(analysis.consensus_candidates)} consensus, "
            f"{len(analysis.conflicts)} conflicts"
        )

        # Build prompt
        prompt = self._build_synthesis_prompt(
            original_query=original_query,
            clarifications=clarifications or {},
            angles=angles,
            reports=reports,
            analysis=analysis,
        )

        # Generate synthesis with streaming
        try:
            synthesis_text = ""
            chunk_buffer = ""
            CHUNK_SIZE = 50  # Characters to buffer before emitting

            async for chunk in self.llm.stream_completion(
                messages=[
                    {"role": "system", "content": "You are Margot, an expert research synthesizer."},
                    {"role": "user", "content": prompt},
                ],
                model=self.config.model,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            ):
                synthesis_text += chunk
                chunk_buffer += chunk

                # Emit chunks to stream synthesis in real-time
                if len(chunk_buffer) >= CHUNK_SIZE and self.emit_event:
                    await self.emit_event({
                        "type": "deep_v2_synthesis_chunk",
                        "chunk": chunk_buffer,
                        "total_length": len(synthesis_text),
                    })
                    chunk_buffer = ""

            # Emit any remaining buffer
            if chunk_buffer and self.emit_event:
                await self.emit_event({
                    "type": "deep_v2_synthesis_chunk",
                    "chunk": chunk_buffer,
                    "total_length": len(synthesis_text),
                })

        except Exception as e:
            logger.error(f"[SYNTHESIS] LLM error: {e}")
            synthesis_text = f"# Synthesis Error\n\nFailed to generate synthesis: {e}"

        # Parse the synthesis
        result = self._parse_synthesis(synthesis_text)
        result.word_count = len(synthesis_text.split())
        result.generation_time = time.time() - start_time

        # Emit event
        if self.emit_event:
            await self.emit_event({
                "type": "deep_v2_synthesis_complete",
                "word_count": result.word_count,
                "consensus_count": len(result.consensus_findings),
                "disagreement_count": len(result.disagreements),
                "generation_time": result.generation_time,
            })

        logger.info(
            f"[SYNTHESIS] Complete: {result.word_count} words in {result.generation_time:.1f}s"
        )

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
                    "confidence": finding.confidence.value,
                    "evidence": finding.evidence
                })

        # Find similar claims (potential consensus)
        consensus_candidates = self._find_similar_claims(all_claims)

        # Find conflicting claims
        conflicts = self._find_conflicting_claims(all_claims)

        # Analyze cross-references for patterns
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
        Find claims that multiple agents support using keyword overlap.
        """
        # Group claims by key terms
        term_to_claims = defaultdict(list)

        for claim in claims:
            # Extract key terms
            terms = set(claim["claim"].lower().split())
            # Remove stop words
            terms = terms - self.STOP_WORDS

            for term in terms:
                if len(term) > 4:  # Only meaningful terms
                    term_to_claims[term].append(claim)

        # Find terms with claims from multiple agents
        consensus = []
        seen_agent_combos = set()

        for term, related_claims in term_to_claims.items():
            agents = set(c["agent_id"] for c in related_claims)
            if len(agents) >= 2:
                combo = frozenset(agents)
                if combo not in seen_agent_combos:
                    seen_agent_combos.add(combo)
                    consensus.append(ConsensusClaim(
                        term=term,
                        supporting_agents=list(agents),
                        claims=[c["claim"] for c in related_claims]
                    ))

        # Sort by number of supporting agents (descending)
        consensus.sort(key=lambda c: len(c.supporting_agents), reverse=True)

        return consensus[:10]  # Top 10 consensus candidates

    def _find_conflicting_claims(
        self,
        claims: List[Dict]
    ) -> List[ConflictingClaims]:
        """
        Find claims that appear to conflict.
        """
        conflicts = []

        for i, claim1 in enumerate(claims):
            for claim2 in claims[i + 1:]:
                # Only compare claims from different agents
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

        # Negation patterns
        negations = ["not", "didn't", "doesn't", "wasn't", "weren't", "no ", "never", "false", "incorrect"]

        # Check if one has negation and they share key terms
        c1_negated = any(neg in c1 for neg in negations)
        c2_negated = any(neg in c2 for neg in negations)

        if c1_negated != c2_negated:
            # One negated, one not - check term overlap
            terms1 = set(c1.split()) - self.STOP_WORDS - {"not", "no"}
            terms2 = set(c2.split()) - self.STOP_WORDS - {"not", "no"}
            overlap = len(terms1 & terms2)
            if overlap >= 3:
                return True

        # Check for contrasting patterns
        contrasts = [
            ("increase", "decrease"),
            ("more", "less"),
            ("higher", "lower"),
            ("better", "worse"),
            ("positive", "negative"),
            ("success", "failure"),
            ("true", "false"),
        ]

        for word1, word2 in contrasts:
            if (word1 in c1 and word2 in c2) or (word2 in c1 and word1 in c2):
                # Check if they're about the same topic
                terms1 = set(c1.split()) - self.STOP_WORDS - {word1, word2}
                terms2 = set(c2.split()) - self.STOP_WORDS - {word1, word2}
                if len(terms1 & terms2) >= 2:
                    return True

        return False

    def _analyze_cross_references(
        self,
        reports: List[ResearchReport]
    ) -> List[str]:
        """
        Analyze cross-references to find patterns.
        """
        patterns = []

        # Count connection types
        connection_counts = defaultdict(int)
        agent_connections = defaultdict(list)

        for report in reports:
            for cr in report.cross_references or []:
                connection_counts[cr.connection_type] += 1
                agent_connections[report.agent_id].append(cr.other_agent_id)

        # Generate pattern descriptions
        if connection_counts.get("supports", 0) > 2:
            patterns.append("Multiple agents found supporting evidence for each other's claims")

        if connection_counts.get("contradicts", 0) > 1:
            patterns.append("Some agents found contradicting evidence")

        if connection_counts.get("extends", 0) > 2:
            patterns.append("Agents extended each other's findings with additional context")

        return patterns

    def _build_synthesis_prompt(
        self,
        original_query: str,
        clarifications: Dict[str, Any],
        angles: List[AngleAssignment],
        reports: List[ResearchReport],
        analysis: CrossReportAnalysis,
    ) -> str:
        """
        Build the complete synthesis prompt.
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
            f"- **Agent {a.angle_id}** ({a.assigned_agent or 'Unknown'}): {a.title}\n  {a.description}"
            for a in angles
        ])

        # Format reports content
        reports_content = "\n\n---\n\n".join([
            self._format_report_for_synthesis(r) for r in reports
        ])

        # Generate topic title
        topic_title = self._generate_topic_title(original_query)

        # Add analysis hints
        analysis_hints = f"""
---

## Pre-Analysis Notes

**Potential Consensus Areas** (claims from multiple agents):
{self._format_consensus_hints(analysis.consensus_candidates)}

**Potential Conflicts** (claims that may disagree):
{self._format_conflict_hints(analysis.conflicts)}

{self._format_cross_ref_patterns(analysis.cross_ref_patterns)}

These are hints to guide your synthesis—verify and expand on them.
"""

        # Build final prompt
        prompt = self.prompt_template.format(
            original_query=original_query,
            clarification_context=clarification_context,
            angles_summary=angles_summary,
            reports_content=reports_content,
            topic_title=topic_title,
        )

        return prompt + analysis_hints

    def _format_report_for_synthesis(self, report: ResearchReport) -> str:
        """Format a single report for the synthesis prompt."""
        sections = [
            f"## Agent {report.agent_id}: {report.angle_title}",
            "",
            f"**Executive Summary**: {report.executive_summary}",
            "",
        ]

        if report.findings:
            sections.append("**Key Findings:**")
            for f in report.findings[:5]:
                sections.append(f"- {f.claim} (Confidence: {f.confidence.value})")
            sections.append("")

        if report.contradictions:
            sections.append("**Contradictions Found:**")
            for c in report.contradictions[:3]:
                sections.append(f"- {c}")
            sections.append("")

        if report.novel_insights:
            sections.append("**Novel Insights:**")
            for i in report.novel_insights[:3]:
                sections.append(f"- {i}")
            sections.append("")

        if report.information_gaps:
            sections.append("**Information Gaps:**")
            for g in report.information_gaps[:3]:
                sections.append(f"- {g}")
            sections.append("")

        if report.cross_references:
            sections.append("**Connections to Other Angles:**")
            for cr in report.cross_references[:3]:
                sections.append(
                    f"- Agent {cr.other_agent_id}: {cr.connection_type} - {cr.description[:100]}..."
                )
            sections.append("")

        sections.append(
            f"*{report.searches_performed} searches, {len(report.sources)} sources, "
            f"{report.word_count} words*"
        )

        return "\n".join(sections)

    def _format_consensus_hints(self, consensus: List[ConsensusClaim]) -> str:
        """Format consensus hints for the prompt."""
        if not consensus:
            return "- No obvious consensus patterns detected"

        hints = []
        for c in consensus[:5]:
            agents_str = ", ".join(f"Agent {a}" for a in c.supporting_agents)
            hints.append(f"- **{c.term}**: Mentioned by {agents_str}")

        return "\n".join(hints)

    def _format_conflict_hints(self, conflicts: List[ConflictingClaims]) -> str:
        """Format conflict hints for the prompt."""
        if not conflicts:
            return "- No obvious conflicts detected"

        hints = []
        for c in conflicts[:3]:
            hints.append(
                f"- Agent {c.agent_1} vs Agent {c.agent_2}: "
                f"'{c.claim_1[:50]}...' vs '{c.claim_2[:50]}...'"
            )

        return "\n".join(hints)

    def _format_cross_ref_patterns(self, patterns: List[str]) -> str:
        """Format cross-reference patterns."""
        if not patterns:
            return ""

        return "\n**Cross-Reference Patterns**:\n" + "\n".join(f"- {p}" for p in patterns)

    def _generate_topic_title(self, query: str) -> str:
        """Generate a concise topic title from the query."""
        # Remove question words
        title = query.strip()
        for word in ["what", "why", "how", "when", "where", "who", "is", "are", "was", "were"]:
            if title.lower().startswith(word + " "):
                title = title[len(word) + 1:]
                break

        # Remove trailing question marks and clean up
        title = title.rstrip("?").strip()

        # Capitalize first letter
        if title:
            title = title[0].upper() + title[1:]

        # Truncate if too long
        if len(title) > 60:
            title = title[:57] + "..."

        return title

    def _parse_synthesis(self, synthesis_text: str) -> SynthesisResult:
        """
        Parse the synthesis text to extract structured components.
        """
        result = SynthesisResult(synthesis_text=synthesis_text)

        # Extract Executive Summary
        exec_match = re.search(
            r'##\s*Executive Summary\s*\n(.*?)(?=\n##|\n---|\Z)',
            synthesis_text,
            re.DOTALL | re.IGNORECASE
        )
        if exec_match:
            result.executive_summary = exec_match.group(1).strip()

        # Extract Consensus Findings
        consensus_match = re.search(
            r'##\s*Consensus\s*(?:Findings?)?\s*\n(.*?)(?=\n##|\n---|\Z)',
            synthesis_text,
            re.DOTALL | re.IGNORECASE
        )
        if consensus_match:
            result.consensus_findings = self._parse_findings_section(
                consensus_match.group(1)
            )

        # Extract Disagreements
        disagree_match = re.search(
            r'##\s*(?:Key\s*)?Disagreements?\s*(?:&\s*Tensions?)?\s*\n(.*?)(?=\n##|\n---|\Z)',
            synthesis_text,
            re.DOTALL | re.IGNORECASE
        )
        if disagree_match:
            result.disagreements = self._parse_disagreements_section(
                disagree_match.group(1)
            )

        # Extract Cross-Cutting Insights
        insights_match = re.search(
            r'##\s*Cross-?Cutting\s*Insights?\s*\n(.*?)(?=\n##|\n---|\Z)',
            synthesis_text,
            re.DOTALL | re.IGNORECASE
        )
        if insights_match:
            result.cross_cutting_insights = self._parse_list_section(
                insights_match.group(1)
            )

        # Extract Remaining Questions
        questions_match = re.search(
            r'##\s*Remaining\s*Questions?\s*\n(.*?)(?=\n##|\n---|\Z)',
            synthesis_text,
            re.DOTALL | re.IGNORECASE
        )
        if questions_match:
            result.remaining_questions = self._parse_list_section(
                questions_match.group(1)
            )

        # Extract Actionable Conclusions
        actions_match = re.search(
            r'##\s*Actionable\s*Conclusions?\s*\n(.*?)(?=\n##|\n---|\Z)',
            synthesis_text,
            re.DOTALL | re.IGNORECASE
        )
        if actions_match:
            result.actionable_conclusions = self._parse_list_section(
                actions_match.group(1)
            )

        return result

    def _parse_findings_section(self, section: str) -> List[Dict[str, Any]]:
        """Parse the consensus findings section."""
        findings = []

        # Split by ### Finding headers
        finding_blocks = re.split(r'###\s+(?:Finding\s+)?\d*:?\s*', section)

        for block in finding_blocks[1:]:  # Skip first empty split
            if not block.strip():
                continue

            finding = {}

            # First line is the statement
            lines = block.strip().split('\n')
            finding["statement"] = lines[0].strip()

            # Extract confidence
            conf_match = re.search(r'\*\*Confidence\*\*:\s*(\w+)', block, re.IGNORECASE)
            if conf_match:
                finding["confidence"] = conf_match.group(1)

            # Extract supporting agents
            agents_match = re.search(
                r'\*\*Supporting (?:Agents?|Evidence)\*\*:?\s*(.*?)(?=\n\n|\*\*|\Z)',
                block,
                re.DOTALL | re.IGNORECASE
            )
            if agents_match:
                finding["supporting_evidence"] = agents_match.group(1).strip()

            if finding.get("statement"):
                findings.append(finding)

        return findings

    def _parse_disagreements_section(self, section: str) -> List[Dict[str, Any]]:
        """Parse the disagreements section."""
        disagreements = []

        # Split by ### headers
        blocks = re.split(r'###\s+(?:Tension\s+)?\d*:?\s*', section)

        for block in blocks[1:]:
            if not block.strip():
                continue

            disagreement = {}

            lines = block.strip().split('\n')
            disagreement["topic"] = lines[0].strip()

            # Extract positions
            agent_x_match = re.search(
                r'\*\*Agent\s*\d?\s*(?:says)?\*\*:?\s*(.*?)(?=\*\*|\Z)',
                block,
                re.DOTALL | re.IGNORECASE
            )
            if agent_x_match:
                disagreement["position_1"] = agent_x_match.group(1).strip()

            # Extract assessment
            assess_match = re.search(
                r'\*\*Assessment\*\*:?\s*(.*?)(?=\n\n|\Z)',
                block,
                re.DOTALL | re.IGNORECASE
            )
            if assess_match:
                disagreement["assessment"] = assess_match.group(1).strip()

            if disagreement.get("topic"):
                disagreements.append(disagreement)

        return disagreements

    def _parse_list_section(self, section: str) -> List[str]:
        """Parse a section with a list of items."""
        items = []

        for line in section.strip().split('\n'):
            line = line.strip()
            if line.startswith('-') or line.startswith('*') or line.startswith('•'):
                item = line[1:].strip()
                if item:
                    items.append(item)
            elif re.match(r'^\d+\.', line):
                item = re.sub(r'^\d+\.\s*', '', line).strip()
                if item:
                    items.append(item)

        return items


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

def get_synthesis_service(
    config: Optional[SynthesisConfig] = None,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> SynthesisService:
    """Create a new SynthesisService instance."""
    return SynthesisService(config=config, emit_event=emit_event)


async def generate_synthesis(
    original_query: str,
    angles: List[AngleAssignment],
    reports: List[ResearchReport],
    clarifications: Optional[Dict[str, Any]] = None,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> SynthesisResult:
    """
    Quick function to generate synthesis.

    Args:
        original_query: The research query
        angles: Research angles
        reports: All research reports
        clarifications: Optional user clarifications
        emit_event: Optional SSE callback

    Returns:
        SynthesisResult
    """
    service = SynthesisService(emit_event=emit_event)
    return await service.generate_synthesis(
        original_query=original_query,
        angles=angles,
        reports=reports,
        clarifications=clarifications,
    )
