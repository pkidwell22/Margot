"""
Research Subagent

Lightweight agent that explores one research perspective.
Runs an iterative search-evaluate-extract loop until sufficient coverage.
"""

import asyncio
import logging
import re
from typing import List, Optional, Dict, Any, Callable, Awaitable
from datetime import datetime
from urllib.parse import urlparse

from app.models.research import (
    Perspective, Source, SourceType, Finding, FindingConfidence,
    SubagentTask, SubagentStatus, ResearchEvent, ResearchEventType,
    ResearchPhase, KnowledgeGraphNode
)
from app.services.llm_service import LLMService
from app.services.firecrawl_service import FirecrawlService

logger = logging.getLogger(__name__)


# ============================================================================
# SUBAGENT RESULT
# ============================================================================

class SubagentResult:
    """Result from a subagent's research"""

    def __init__(
        self,
        task: SubagentTask,
        sources: List[Source],
        findings: List[Finding],
        entities: List[KnowledgeGraphNode],
        coverage_score: float,
        error: Optional[str] = None
    ):
        self.task = task
        self.sources = sources
        self.findings = findings
        self.entities = entities
        self.coverage_score = coverage_score
        self.error = error

    @property
    def success(self) -> bool:
        return self.error is None and len(self.findings) > 0


# ============================================================================
# RESEARCH SUBAGENT
# ============================================================================

class ResearchSubagent:
    """
    A lightweight research agent that explores one perspective.

    Process:
    1. Generate search queries based on perspective questions
    2. Execute searches (parallel when possible)
    3. Evaluate result quality and relevance
    4. Extract key findings
    5. Identify coverage gaps
    6. Iterate until sufficient coverage or max iterations
    """

    def __init__(
        self,
        task: SubagentTask,
        llm_service: LLMService,
        search_service: FirecrawlService,
        max_iterations: int = 5,
        max_sources: int = 15,
        parallel_searches: int = 3
    ):
        self.task = task
        self.llm = llm_service
        self.search = search_service
        self.max_iterations = max_iterations
        self.max_sources = max_sources
        self.parallel_searches = parallel_searches

        # State
        self.sources: List[Source] = []
        self.findings: List[Finding] = []
        self.entities: List[KnowledgeGraphNode] = []
        self.queries_executed: List[str] = []
        self.questions_answered: Dict[str, bool] = {
            q: False for q in task.perspective.key_questions
        }

    async def research(
        self,
        emit_event: Optional[Callable[[ResearchEvent], Awaitable[None]]] = None,
        research_id: str = ""
    ) -> SubagentResult:
        """
        Execute the research loop for this perspective.

        Args:
            emit_event: Callback to emit SSE events
            research_id: ID of the parent research session

        Returns:
            SubagentResult with sources, findings, and coverage score
        """
        logger.info(f"[SUBAGENT] Starting research for perspective: {self.task.perspective.name}")
        self.task.status = SubagentStatus.SEARCHING
        self.task.started_at = datetime.utcnow()

        if emit_event:
            await emit_event(ResearchEvent(
                event_type=ResearchEventType.SUBAGENT_STARTED,
                research_id=research_id,
                phase=ResearchPhase.RESEARCHING,
                progress_percent=0,
                data={
                    "subagent_id": self.task.id,
                    "perspective": self.task.perspective.name,
                    "questions_count": len(self.task.perspective.key_questions)
                }
            ))

        try:
            for iteration in range(self.max_iterations):
                self.task.iterations = iteration + 1

                # Step 1: Generate search queries
                queries = await self._generate_queries(iteration)
                if not queries:
                    logger.info(f"[SUBAGENT] No more queries to execute, stopping")
                    break

                # Step 2: Execute searches in parallel
                self.task.status = SubagentStatus.SEARCHING
                new_sources = await self._execute_searches(queries, emit_event, research_id)
                self.sources.extend(new_sources)

                # Step 3: Evaluate and extract findings
                self.task.status = SubagentStatus.EXTRACTING
                new_findings = await self._extract_findings(new_sources, emit_event, research_id)
                self.findings.extend(new_findings)

                # Step 4: Extract entities for knowledge graph
                new_entities = await self._extract_entities(new_findings)
                self.entities.extend(new_entities)

                # Step 5: Evaluate coverage
                self.task.status = SubagentStatus.EVALUATING
                coverage = await self._evaluate_coverage()
                self.task.coverage_score = coverage

                if emit_event:
                    await emit_event(ResearchEvent(
                        event_type=ResearchEventType.SUBAGENT_UPDATE,
                        research_id=research_id,
                        phase=ResearchPhase.RESEARCHING,
                        progress_percent=0,
                        data={
                            "subagent_id": self.task.id,
                            "perspective": self.task.perspective.name,
                            "iteration": iteration + 1,
                            "sources_count": len(self.sources),
                            "findings_count": len(self.findings),
                            "coverage": coverage
                        }
                    ))

                # Check if we have sufficient coverage
                if coverage >= 0.8:
                    logger.info(f"[SUBAGENT] Sufficient coverage ({coverage:.1%}), stopping")
                    break

                # Check if we've hit source limit
                if len(self.sources) >= self.max_sources:
                    logger.info(f"[SUBAGENT] Hit source limit ({self.max_sources}), stopping")
                    break

                # Step 6: Identify gaps for next iteration
                self.task.status = SubagentStatus.ITERATING

            # Mark complete
            self.task.status = SubagentStatus.COMPLETE
            self.task.completed_at = datetime.utcnow()
            self.task.sources_found = [s.id for s in self.sources]
            self.task.findings_extracted = [f.id for f in self.findings]

            if emit_event:
                await emit_event(ResearchEvent(
                    event_type=ResearchEventType.SUBAGENT_COMPLETE,
                    research_id=research_id,
                    phase=ResearchPhase.RESEARCHING,
                    progress_percent=0,
                    data={
                        "subagent_id": self.task.id,
                        "perspective": self.task.perspective.name,
                        "sources_count": len(self.sources),
                        "findings_count": len(self.findings),
                        "coverage": self.task.coverage_score,
                        "iterations": self.task.iterations
                    }
                ))

            return SubagentResult(
                task=self.task,
                sources=self.sources,
                findings=self.findings,
                entities=self.entities,
                coverage_score=self.task.coverage_score
            )

        except Exception as e:
            logger.error(f"[SUBAGENT] Error in research: {e}")
            self.task.status = SubagentStatus.FAILED
            self.task.error = str(e)
            self.task.completed_at = datetime.utcnow()

            return SubagentResult(
                task=self.task,
                sources=self.sources,
                findings=self.findings,
                entities=self.entities,
                coverage_score=self.task.coverage_score,
                error=str(e)
            )

    async def _generate_queries(self, iteration: int) -> List[str]:
        """
        Generate search queries based on perspective and current progress.

        First iteration: Based on key questions
        Later iterations: Based on gaps identified
        """
        if iteration == 0:
            # First iteration: generate from key questions
            return await self._generate_initial_queries()
        else:
            # Later iterations: generate from gaps
            return await self._generate_gap_queries()

    async def _generate_initial_queries(self) -> List[str]:
        """Generate search queries from perspective key questions."""
        perspective = self.task.perspective

        prompt = f"""Generate {self.parallel_searches} specific web search queries to research this perspective.

Perspective: {perspective.name}
Description: {perspective.description}

Key Questions to Answer:
{chr(10).join(f"- {q}" for q in perspective.key_questions)}

Requirements:
1. Each query should be 3-8 words (optimal for search engines)
2. Queries should be specific, not generic
3. Include relevant keywords that would appear in authoritative sources
4. Don't include meta-words like "research" or "information about"

Respond with just the queries, one per line:"""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.5,
                max_tokens=200
            )

            queries = []
            for line in response.get("content", "").strip().split("\n"):
                line = line.strip()
                # Clean up numbering/bullets
                if line and len(line) > 5:
                    for prefix in ["- ", "\u2022 ", "* ", "1. ", "2. ", "3. ", "4. ", "5. "]:
                        if line.startswith(prefix):
                            line = line[len(prefix):]
                    queries.append(line)

            return queries[:self.parallel_searches]

        except Exception as e:
            logger.warning(f"[SUBAGENT] Failed to generate queries: {e}")
            # Fallback: use first key question as query
            return [self.task.perspective.key_questions[0]] if self.task.perspective.key_questions else []

    async def _generate_gap_queries(self) -> List[str]:
        """Generate queries to fill gaps in coverage."""
        # Find unanswered questions
        unanswered = [q for q, answered in self.questions_answered.items() if not answered]

        if not unanswered:
            return []

        # Get what we've learned so far
        findings_summary = "\n".join(f"- {f.content[:100]}..." for f in self.findings[:5])

        prompt = f"""Generate {min(self.parallel_searches, len(unanswered))} search queries to fill gaps in this research.

Perspective: {self.task.perspective.name}

Questions Still Unanswered:
{chr(10).join(f"- {q}" for q in unanswered[:3])}

What We've Found So Far:
{findings_summary if findings_summary else "No findings yet"}

Previous Queries Used:
{chr(10).join(f"- {q}" for q in self.queries_executed[-5:])}

Generate NEW queries (different from previous) that might answer the unanswered questions.
Each query should be 3-8 words.

Respond with just the queries, one per line:"""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.6,
                max_tokens=150
            )

            queries = []
            for line in response.get("content", "").strip().split("\n"):
                line = line.strip()
                if line and len(line) > 5 and line not in self.queries_executed:
                    for prefix in ["- ", "\u2022 ", "* "]:
                        if line.startswith(prefix):
                            line = line[len(prefix):]
                    queries.append(line)

            return queries[:self.parallel_searches]

        except Exception as e:
            logger.warning(f"[SUBAGENT] Failed to generate gap queries: {e}")
            return []

    async def _execute_searches(
        self,
        queries: List[str],
        emit_event: Optional[Callable[[ResearchEvent], Awaitable[None]]],
        research_id: str
    ) -> List[Source]:
        """Execute multiple searches in parallel."""
        self.queries_executed.extend(queries)
        self.task.queries_executed.extend(queries)

        # Execute searches in parallel
        search_tasks = [
            self.search.search_web(query=q, num_results=5)
            for q in queries
        ]

        results = await asyncio.gather(*search_tasks, return_exceptions=True)

        # Process results
        sources = []
        for query, result in zip(queries, results):
            if isinstance(result, Exception):
                logger.warning(f"[SUBAGENT] Search failed for '{query}': {result}")
                continue

            # Handle FirecrawlService response format
            if isinstance(result, dict):
                if not result.get("success", False):
                    logger.warning(f"[SUBAGENT] Search unsuccessful for '{query}'")
                    continue
                items = result.get("results", [])
            else:
                items = result if isinstance(result, list) else []

            for item in items:
                source = Source(
                    type=SourceType.WEB,
                    title=item.get("title", "Untitled"),
                    url=item.get("url"),
                    domain=self._extract_domain(item.get("url", "")),
                    snippet=item.get("snippet", item.get("description")),
                    perspective_id=self.task.perspective.id,
                    relevance_score=self._estimate_relevance(item, query)
                )
                sources.append(source)

                # Emit event
                if emit_event:
                    await emit_event(ResearchEvent(
                        event_type=ResearchEventType.SOURCE_FOUND,
                        research_id=research_id,
                        phase=ResearchPhase.RESEARCHING,
                        progress_percent=0,
                        data={
                            "subagent_id": self.task.id,
                            "perspective": self.task.perspective.name,
                            "source": {
                                "id": source.id,
                                "title": source.title[:60],
                                "domain": source.domain,
                                "relevance": source.relevance_score
                            }
                        }
                    ))

        # Sort by relevance and deduplicate by URL
        seen_urls = set()
        unique_sources = []
        for s in sorted(sources, key=lambda x: x.relevance_score, reverse=True):
            if s.url and s.url not in seen_urls:
                seen_urls.add(s.url)
                unique_sources.append(s)

        return unique_sources

    async def _extract_findings(
        self,
        sources: List[Source],
        emit_event: Optional[Callable[[ResearchEvent], Awaitable[None]]],
        research_id: str
    ) -> List[Finding]:
        """Extract key findings from sources."""
        if not sources:
            return []

        # Prepare source content for extraction
        source_text = "\n\n".join([
            f"Source {i+1}: {s.title}\n{s.snippet or 'No snippet'}"
            for i, s in enumerate(sources[:10])
        ])

        prompt = f"""Extract key findings from these sources for this research perspective.

Perspective: {self.task.perspective.name}
Key Questions:
{chr(10).join(f"- {q}" for q in self.task.perspective.key_questions[:3])}

Sources:
{source_text}

For each finding, provide:
1. A clear, factual statement (1-2 sentences)
2. Which source(s) support it (by number)
3. Confidence level (HIGH if multiple sources agree, MEDIUM if single authoritative source, LOW otherwise)

Respond in this format (one finding per block):
FINDING: [statement]
SOURCES: [1, 2, ...]
CONFIDENCE: [HIGH/MEDIUM/LOW]

---

Extract 3-6 key findings:"""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=600
            )

            findings = self._parse_findings(response.get("content", ""), sources)

            # Emit events for each finding
            for finding in findings:
                if emit_event:
                    await emit_event(ResearchEvent(
                        event_type=ResearchEventType.FACT_EXTRACTED,
                        research_id=research_id,
                        phase=ResearchPhase.RESEARCHING,
                        progress_percent=0,
                        data={
                            "subagent_id": self.task.id,
                            "perspective": self.task.perspective.name,
                            "finding": {
                                "id": finding.id,
                                "content": finding.content[:150],
                                "confidence": finding.confidence,
                                "source_count": len(finding.source_ids)
                            }
                        }
                    ))

            return findings

        except Exception as e:
            logger.warning(f"[SUBAGENT] Failed to extract findings: {e}")
            return []

    def _parse_findings(self, content: str, sources: List[Source]) -> List[Finding]:
        """Parse LLM response into Finding objects."""
        findings = []
        blocks = content.split("---")

        for block in blocks:
            block = block.strip()
            if not block or "FINDING:" not in block:
                continue

            try:
                # Extract finding text
                finding_match = block.split("FINDING:")[1].split("SOURCES:")[0].strip()

                # Extract source numbers
                sources_match = block.split("SOURCES:")[1].split("CONFIDENCE:")[0].strip()
                source_nums = [int(s.strip()) for s in sources_match.replace("[", "").replace("]", "").split(",") if s.strip().isdigit()]

                # Extract confidence
                conf_text = block.split("CONFIDENCE:")[-1].strip().upper()
                confidence = FindingConfidence.MEDIUM
                if "HIGH" in conf_text:
                    confidence = FindingConfidence.HIGH
                elif "LOW" in conf_text:
                    confidence = FindingConfidence.LOW

                # Map source numbers to IDs
                source_ids = []
                for num in source_nums:
                    if 1 <= num <= len(sources):
                        source_ids.append(sources[num - 1].id)

                findings.append(Finding(
                    content=finding_match,
                    source_ids=source_ids,
                    perspective_id=self.task.perspective.id,
                    confidence=confidence,
                    importance=0.8 if confidence == FindingConfidence.HIGH else 0.6
                ))

            except Exception as e:
                logger.warning(f"[SUBAGENT] Failed to parse finding block: {e}")
                continue

        return findings

    async def _extract_entities(self, findings: List[Finding]) -> List[KnowledgeGraphNode]:
        """Extract entities from findings for knowledge graph."""
        if not findings:
            return []

        findings_text = "\n".join(f"- {f.content}" for f in findings)

        prompt = f"""Extract key entities (people, companies, technologies, concepts) from these findings.

Findings:
{findings_text}

For each entity, provide:
- Name (proper capitalization)
- Type (person/company/technology/concept/organization)

Respond in format:
ENTITY: [name] | TYPE: [type]

Extract 3-8 most important entities:"""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=300
            )

            entities = []
            for line in response.get("content", "").strip().split("\n"):
                if "ENTITY:" in line and "TYPE:" in line:
                    try:
                        name = line.split("ENTITY:")[1].split("|")[0].strip()
                        type_ = line.split("TYPE:")[-1].strip().lower()

                        entities.append(KnowledgeGraphNode(
                            name=name,
                            type=type_,
                            source_ids=[f.id for f in findings[:3]]
                        ))
                    except Exception:
                        continue

            return entities

        except Exception as e:
            logger.warning(f"[SUBAGENT] Failed to extract entities: {e}")
            return []

    async def _evaluate_coverage(self) -> float:
        """
        Evaluate how well the key questions have been answered.
        Returns a score from 0.0 to 1.0.
        """
        if not self.findings:
            return 0.0

        questions = self.task.perspective.key_questions
        findings_text = "\n".join(f"- {f.content}" for f in self.findings)

        prompt = f"""Evaluate how well these findings answer the research questions.

Questions:
{chr(10).join(f"{i+1}. {q}" for i, q in enumerate(questions))}

Findings:
{findings_text}

For each question, respond with:
Q[number]: ANSWERED or PARTIAL or UNANSWERED

Then provide an overall coverage score from 0.0 to 1.0."""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=200
            )

            content = response.get("content", "")

            # Update questions_answered
            for i, q in enumerate(questions):
                key = f"Q{i+1}"
                if key in content:
                    line_after_key = content.split(key)[1].split("\n")[0]
                    if "ANSWERED" in line_after_key and "UNANSWERED" not in line_after_key:
                        self.questions_answered[q] = True

            # Extract overall score
            scores = re.findall(r"(\d\.\d+)", content)
            if scores:
                return min(float(scores[-1]), 1.0)

            # Calculate from answered questions
            answered = sum(1 for v in self.questions_answered.values() if v)
            return answered / len(questions) if questions else 0.0

        except Exception as e:
            logger.warning(f"[SUBAGENT] Failed to evaluate coverage: {e}")
            # Rough estimate based on findings count
            return min(len(self.findings) / 5, 1.0)

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL."""
        try:
            parsed = urlparse(url)
            domain = parsed.netloc
            if domain.startswith("www."):
                domain = domain[4:]
            return domain
        except Exception:
            return ""

    def _estimate_relevance(self, result: Dict, query: str) -> float:
        """Estimate relevance score for a search result."""
        score = 0.5  # Base score

        title = result.get("title", "").lower()
        snippet = result.get("snippet", result.get("description", "")).lower()
        query_words = query.lower().split()

        # Boost for query words in title
        title_matches = sum(1 for w in query_words if w in title)
        score += 0.1 * min(title_matches, 3)

        # Boost for query words in snippet
        snippet_matches = sum(1 for w in query_words if w in snippet)
        score += 0.05 * min(snippet_matches, 4)

        # Boost for authoritative domains
        url = result.get("url", "")
        if any(d in url for d in [".edu", ".gov", "nature.com", "science.org", "arxiv.org"]):
            score += 0.15
        elif any(d in url for d in ["github.com", "medium.com", "blog"]):
            score += 0.05

        return min(score, 1.0)
