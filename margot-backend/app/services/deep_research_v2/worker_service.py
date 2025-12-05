"""
Worker service for Deep Research V2.
Compresses raw web content and agent reports using a cheap, fast LLM.

Token savings: 70-85% reduction in researcher model input tokens.
Cost: ~$0.002 per research query (worker calls).
"""

import asyncio
import json
import logging
from typing import Optional, List
from dataclasses import dataclass, field

from app.services.llm_service import get_llm_service

logger = logging.getLogger(__name__)


# =============================================================================
# CONFIGURATION
# =============================================================================

@dataclass
class WorkerConfig:
    """Configuration for the worker service."""
    model: str = "openai/gpt-4o-mini"
    max_tokens: int = 800
    temperature: float = 0.2
    enabled: bool = True
    compress_threshold: int = 2000  # Only compress if content > threshold chars
    max_content_chars: int = 15000  # Truncate before sending to worker
    parallel_limit: int = 5  # Max concurrent worker calls


# Default configuration
WORKER_CONFIG = WorkerConfig()


# =============================================================================
# RESULT MODELS
# =============================================================================

@dataclass
class CompressedSource:
    """Structured output from web page compression."""
    title: str
    url: str
    date: Optional[str]
    source_tier: str  # tier_1, tier_2, tier_3, tier_4
    credibility_notes: str
    stance: str
    key_claims: List[str]
    entities: List[str]
    relevance_score: float

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "url": self.url,
            "date": self.date,
            "source_tier": self.source_tier,
            "credibility_notes": self.credibility_notes,
            "stance": self.stance,
            "key_claims": self.key_claims,
            "entities": self.entities,
            "relevance_score": self.relevance_score,
        }


@dataclass
class AgentDigest:
    """Compressed summary of an agent's report for cross-pollination."""
    agent_id: int
    angle: str
    key_findings: List[str]
    sources_cited: List[str]
    confidence_level: str  # high, medium, low
    gaps_identified: List[str]
    contradictions: List[str]

    def to_dict(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "angle": self.angle,
            "key_findings": self.key_findings,
            "sources_cited": self.sources_cited,
            "confidence_level": self.confidence_level,
            "gaps_identified": self.gaps_identified,
            "contradictions": self.contradictions,
        }


# =============================================================================
# WORKER SERVICE
# =============================================================================

class WorkerService:
    """
    Compresses raw content using a cheap LLM worker.

    Use cases:
    1. compress_web_result() - Compress raw web pages before researcher sees them
    2. compress_agent_report() - Create peer digests for cross-pollination
    3. compress_batch() - Process multiple items in parallel
    """

    def __init__(self, config: Optional[WorkerConfig] = None):
        self.config = config or WorkerConfig()
        self.llm_service = get_llm_service()
        self._semaphore = asyncio.Semaphore(self.config.parallel_limit)

        # Metrics
        self.total_compressions = 0
        self.total_input_chars = 0
        self.total_output_chars = 0

        logger.info(
            f"[WORKER] Initialized with model={self.config.model}, "
            f"enabled={self.config.enabled}"
        )

    def get_metrics(self) -> dict:
        """Return compression metrics."""
        return {
            "total_compressions": self.total_compressions,
            "total_input_chars": self.total_input_chars,
            "total_output_chars": self.total_output_chars,
            "compression_ratio": (
                self.total_output_chars / self.total_input_chars
                if self.total_input_chars > 0 else 0
            ),
            "chars_saved": self.total_input_chars - self.total_output_chars,
        }

    def reset_metrics(self):
        """Reset compression metrics."""
        self.total_compressions = 0
        self.total_input_chars = 0
        self.total_output_chars = 0

    async def compress_web_result(
        self,
        url: str,
        title: str,
        content: str,
        query_context: str,
        source_type: str = "web_search",
    ) -> CompressedSource:
        """
        Compress a raw web page or knowledge source result into a structured snippet.

        Args:
            url: Source URL
            title: Page title
            content: Raw page content (HTML/text)
            query_context: Research context for relevance scoring
            source_type: The tool that produced this result (for source-specific handling)
                Options: web_search, lookup_wikipedia, search_arxiv, search_pubmed,
                         search_stackexchange, search_news

        Returns:
            CompressedSource with structured extraction

        Token impact:
            Input: 5,000-20,000 tokens (raw page)
            Output: 300-500 tokens (structured JSON)
            Savings: 90-95%
        """
        if not self.config.enabled:
            # Passthrough mode - return minimal structure
            return self._fallback_web_compression(url, title, content, "Worker disabled")

        # Skip compression for small content
        if len(content) < self.config.compress_threshold:
            return CompressedSource(
                title=title or "Unknown",
                url=url,
                date=None,
                source_tier="tier_3",
                credibility_notes="Content too short for compression",
                stance="Unknown",
                key_claims=[content] if content else [],
                entities=[],
                relevance_score=0.5,
            )

        # Truncate very long content
        original_length = len(content)
        if len(content) > self.config.max_content_chars:
            content = content[:self.config.max_content_chars] + "\n\n[CONTENT TRUNCATED]"

        prompt = self._build_web_compression_prompt(url, title, content, query_context, source_type)

        async with self._semaphore:
            try:
                response = await self.llm_service.get_completion(
                    model=self.config.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                )

                result_text = response.get("content", "")
                if not result_text:
                    # Handle response structure variations
                    if hasattr(response, "choices") and response.choices:
                        result_text = response.choices[0].message.content

                parsed = self._parse_json_response(result_text)

                # Update metrics
                self.total_compressions += 1
                self.total_input_chars += original_length
                output_json = json.dumps(parsed)
                self.total_output_chars += len(output_json)

                compressed = CompressedSource(
                    title=parsed.get("title", title) or title,
                    url=url,
                    date=parsed.get("date"),
                    source_tier=parsed.get("source_tier", "tier_3"),
                    credibility_notes=parsed.get("credibility_notes", ""),
                    stance=parsed.get("stance", "Unknown"),
                    key_claims=parsed.get("key_claims", []),
                    entities=parsed.get("entities", []),
                    relevance_score=float(parsed.get("relevance_score", 0.5)),
                )

                logger.info(
                    f"[WORKER] Compressed web result: {original_length} → {len(output_json)} chars "
                    f"({compressed.source_tier}, relevance={compressed.relevance_score:.2f})"
                )

                return compressed

            except Exception as e:
                logger.warning(f"[WORKER] Web compression failed for {url}: {e}")
                return self._fallback_web_compression(url, title, content, str(e))

    async def compress_agent_report(
        self,
        agent_id: int,
        angle: str,
        report: str,
    ) -> AgentDigest:
        """
        Compress an agent's Round 1 report into a digest for cross-pollination.

        Args:
            agent_id: Agent identifier (1-4)
            angle: Research angle description
            report: Full agent report (500-1500 words)

        Returns:
            AgentDigest with key findings for peers

        Token impact:
            Input: 600-2000 tokens (full report)
            Output: 200-400 tokens (digest)
            Savings: 60-80%
        """
        if not self.config.enabled:
            return self._fallback_report_compression(agent_id, angle, report, "Worker disabled")

        prompt = self._build_report_compression_prompt(agent_id, angle, report)

        async with self._semaphore:
            try:
                response = await self.llm_service.get_completion(
                    model=self.config.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=self.config.temperature,
                    max_tokens=600,
                )

                result_text = response.get("content", "")
                if not result_text:
                    if hasattr(response, "choices") and response.choices:
                        result_text = response.choices[0].message.content

                parsed = self._parse_json_response(result_text)

                # Update metrics
                self.total_compressions += 1
                self.total_input_chars += len(report)
                output_json = json.dumps(parsed)
                self.total_output_chars += len(output_json)

                digest = AgentDigest(
                    agent_id=agent_id,
                    angle=angle,
                    key_findings=parsed.get("key_findings", []),
                    sources_cited=parsed.get("sources_cited", []),
                    confidence_level=parsed.get("confidence_level", "medium"),
                    gaps_identified=parsed.get("gaps_identified", []),
                    contradictions=parsed.get("contradictions", []),
                )

                logger.info(
                    f"[WORKER] Compressed agent {agent_id} report: "
                    f"{len(report)} → {len(output_json)} chars, "
                    f"{len(digest.key_findings)} findings"
                )

                return digest

            except Exception as e:
                logger.warning(f"[WORKER] Report compression failed for agent {agent_id}: {e}")
                return self._fallback_report_compression(agent_id, angle, report, str(e))

    async def compress_web_results_batch(
        self,
        results: List[dict],
        query_context: str,
        source_type: str = "web_search",
    ) -> List[CompressedSource]:
        """
        Compress multiple web/knowledge source results in parallel.

        Args:
            results: List of {"url": ..., "title": ..., "content": ...}
            query_context: Research context
            source_type: The tool that produced these results (web_search, search_arxiv, etc.)

        Returns:
            List of CompressedSource objects
        """
        tasks = [
            self.compress_web_result(
                url=r.get("url", ""),
                title=r.get("title", ""),
                content=r.get("content", r.get("snippet", r.get("markdown", ""))),
                query_context=query_context,
                source_type=source_type,
            )
            for r in results
        ]

        compressed = await asyncio.gather(*tasks, return_exceptions=True)

        # Handle any failures
        valid_results = []
        for i, result in enumerate(compressed):
            if isinstance(result, Exception):
                logger.warning(f"[WORKER] Batch compression failed for item {i}: {result}")
                valid_results.append(self._fallback_web_compression(
                    results[i].get("url", ""),
                    results[i].get("title", ""),
                    results[i].get("content", results[i].get("snippet", "")),
                    str(result),
                ))
            else:
                valid_results.append(result)

        return valid_results

    async def compress_agent_reports_batch(
        self,
        reports: List[dict],
    ) -> List[AgentDigest]:
        """
        Compress multiple agent reports in parallel.

        Args:
            reports: List of {"agent_id": ..., "angle": ..., "report": ...}

        Returns:
            List of AgentDigest objects
        """
        tasks = [
            self.compress_agent_report(
                agent_id=r.get("agent_id", 0),
                angle=r.get("angle", r.get("angle_title", "")),
                report=r.get("report", r.get("raw_report", "")),
            )
            for r in reports
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Handle failures
        valid_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.warning(f"[WORKER] Batch report compression failed for item {i}: {result}")
                valid_results.append(self._fallback_report_compression(
                    reports[i].get("agent_id", i),
                    reports[i].get("angle", ""),
                    reports[i].get("report", ""),
                    str(result),
                ))
            else:
                valid_results.append(result)

        return valid_results

    def _build_web_compression_prompt(
        self,
        url: str,
        title: str,
        content: str,
        query_context: str,
        source_type: str = "web_search",
    ) -> str:
        """Build the prompt for web page/knowledge source compression."""
        
        # Source-specific guidance for better extraction
        source_guidance = self._get_source_specific_guidance(source_type)
        
        return f"""You are a research compression worker. Extract key information from this {source_guidance['source_name']}.

RESEARCH CONTEXT: {query_context}

SOURCE URL: {url}
SOURCE TITLE: {title}
SOURCE TYPE: {source_type}

RAW CONTENT:
{content}

---

{source_guidance['extraction_notes']}

Extract and return ONLY a JSON object (no markdown, no explanation):
{{
  "title": "Page title",
  "url": "{url}",
  "date": "Publication date if found, else null",
  "source_tier": "{source_guidance['default_tier']}",
  "credibility_notes": "Brief assessment of source reliability (1 sentence)",
  "stance": "The source's position/angle on the topic (1 sentence)",
  "key_claims": [
    "Specific factual claim with numbers/data if available",
    "Another specific claim",
    "3-7 claims maximum"
  ],
  "entities": ["Key people", "Organizations", "Products", "Technologies mentioned"],
  "relevance_score": 0.0-1.0
}}

{source_guidance['tier_notes']}

CRITICAL: Output ONLY valid JSON. No markdown code blocks. No explanations."""

    def _get_source_specific_guidance(self, source_type: str) -> dict:
        """Get source-specific extraction guidance based on tool type."""
        
        guidance = {
            "web_search": {
                "source_name": "web page",
                "default_tier": "tier_2|tier_3",
                "extraction_notes": "Focus on factual claims with supporting evidence.",
                "tier_notes": """SOURCE TIER DEFINITIONS:
- tier_1: Primary sources - official documentation, peer-reviewed research, government sites (.gov), original announcements
- tier_2: Expert sources - reputable news (NYT, Reuters), industry reports (Gartner, McKinsey), established tech blogs, company engineering blogs
- tier_3: Community sources - forums, Reddit, Stack Overflow, personal blogs, user-generated content
- tier_4: Unreliable - outdated (>2 years for tech topics), SEO spam, suspected bias, anonymous sources"""
            },
            "search_arxiv": {
                "source_name": "arXiv preprint",
                "default_tier": "tier_1",
                "extraction_notes": """ACADEMIC PAPER FOCUS:
- Extract methodology and key results
- Note statistical significance if mentioned (p-values, confidence intervals)
- Identify limitations acknowledged by authors
- Look for comparison to prior work/baselines
- Extract specific metrics and benchmarks
- Note the paper's main contribution claim""",
                "tier_notes": """SOURCE TIER FOR ACADEMIC:
- tier_1: arXiv papers are preprints (not peer-reviewed) but from credible academic sources
- Assign tier_1 if from major institutions/known researchers
- Assign tier_2 if methodology seems sound but authors unknown
- Note: arXiv content may not be peer-reviewed yet"""
            },
            "search_pubmed": {
                "source_name": "PubMed/biomedical research paper",
                "default_tier": "tier_1",
                "extraction_notes": """BIOMEDICAL RESEARCH FOCUS:
- Extract study design (RCT, cohort, meta-analysis, case study)
- Note sample size and population studied
- Extract primary outcomes and effect sizes
- Identify statistical significance (p-values, CIs)
- Note any conflicts of interest or funding sources
- Extract clinical implications if stated
- Look for limitations section""",
                "tier_notes": """SOURCE TIER FOR BIOMEDICAL:
- tier_1: Peer-reviewed research, meta-analyses, systematic reviews, clinical trials
- tier_2: Case studies, observational studies from reputable journals
- tier_3: Conference abstracts, preliminary findings
- tier_4: Retracted papers, predatory journals"""
            },
            "search_stackexchange": {
                "source_name": "Stack Exchange Q&A",
                "default_tier": "tier_3",
                "extraction_notes": """COMMUNITY Q&A FOCUS:
- Prioritize ACCEPTED answers and high-vote answers
- Extract specific solutions with code examples
- Note vote counts as credibility signals
- Look for official documentation links cited
- Extract common pitfalls or gotchas mentioned
- Note any updates or edits indicating evolving best practices""",
                "tier_notes": """SOURCE TIER FOR COMMUNITY:
- tier_2: Highly upvoted answers (100+), answers from recognized experts, with documentation links
- tier_3: Standard accepted answers with moderate votes (10-99)
- tier_4: Low-vote answers, disputed solutions, outdated content"""
            },
            "lookup_wikipedia": {
                "source_name": "Wikipedia article",
                "default_tier": "tier_2",
                "extraction_notes": """WIKIPEDIA FOCUS:
- Wikipedia is an encyclopedia - neutral, factual overview
- Extract definitions and key concepts
- Look for citations to primary sources
- Note "citation needed" flags as credibility concerns
- Extract key dates, figures, and established facts
- Identify linked primary sources for deeper research""",
                "tier_notes": """SOURCE TIER FOR WIKIPEDIA:
- tier_2: Well-cited articles on established topics
- tier_3: Articles with citation needed flags, stubs, or controversial topics
- Use Wikipedia for overview, but prefer its cited sources for claims"""
            },
            "search_news": {
                "source_name": "news article",
                "default_tier": "tier_2",
                "extraction_notes": """NEWS ARTICLE FOCUS:
- Note publication date prominently (recency matters)
- Extract primary source quotes and attributions
- Identify if this is original reporting vs aggregation
- Note the news outlet's credibility and potential biases
- Extract specific facts, figures, and named sources
- Look for official statements or documents cited""",
                "tier_notes": """SOURCE TIER FOR NEWS:
- tier_1: Original reporting from established outlets (NYT, Reuters, AP, WSJ)
- tier_2: Major regional/specialty news, reputable aggregation with attribution
- tier_3: Tabloids, opinion pieces, blogs with news-style content
- tier_4: Known partisan sources, clickbait, unverified claims"""
            },
        }
        
        return guidance.get(source_type, guidance["web_search"])

    def _build_report_compression_prompt(
        self,
        agent_id: int,
        angle: str,
        report: str,
    ) -> str:
        """Build the prompt for agent report compression."""
        return f"""You are a research summarization worker. Create a peer digest from this research report.

AGENT ID: {agent_id}
RESEARCH ANGLE: {angle}

FULL REPORT:
{report}

---

Create a concise digest for peer researchers. Return ONLY a JSON object (no markdown, no explanation):
{{
  "agent_id": {agent_id},
  "angle": "{angle}",
  "key_findings": [
    "Most important finding with specific data",
    "Second key finding",
    "Up to 10 findings, prioritized by importance"
  ],
  "sources_cited": ["url1", "url2", "extract URLs mentioned in report"],
  "confidence_level": "high|medium|low",
  "gaps_identified": ["What this research couldn't determine", "Areas needing more investigation"],
  "contradictions": ["Any conflicting information found between sources"]
}}

FOCUS: Extract ACTIONABLE findings that other researchers need to know. Include specific numbers, percentages, dates when available.

CRITICAL: Output ONLY valid JSON. No markdown code blocks. No explanations."""

    def _parse_json_response(self, text: str) -> dict:
        """Parse JSON from LLM response, handling common issues."""
        if not text:
            return {}

        # Strip whitespace
        text = text.strip()

        # Remove markdown code blocks if present
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]

        if text.endswith("```"):
            text = text[:-3]

        text = text.strip()

        # Try to parse
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Try to find JSON object in text
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                try:
                    return json.loads(text[start:end])
                except json.JSONDecodeError:
                    pass
            return {}

    def _fallback_web_compression(
        self,
        url: str,
        title: str,
        content: str,
        reason: str = "Compression failed",
    ) -> CompressedSource:
        """Fallback when compression fails - use truncated raw content."""
        return CompressedSource(
            title=title or "Unknown",
            url=url,
            date=None,
            source_tier="tier_3",
            credibility_notes=f"{reason} - using raw excerpt",
            stance="Unknown",
            key_claims=[content[:800] + "..." if len(content) > 800 else content] if content else [],
            entities=[],
            relevance_score=0.3,
        )

    def _fallback_report_compression(
        self,
        agent_id: int,
        angle: str,
        report: str,
        reason: str = "Compression failed",
    ) -> AgentDigest:
        """Fallback when report compression fails."""
        return AgentDigest(
            agent_id=agent_id,
            angle=angle,
            key_findings=[report[:600] + "..." if len(report) > 600 else report] if report else [],
            sources_cited=[],
            confidence_level="low",
            gaps_identified=[reason],
            contradictions=[],
        )


# =============================================================================
# SINGLETON
# =============================================================================

_worker_service: Optional[WorkerService] = None


def get_worker_service(config: Optional[WorkerConfig] = None) -> WorkerService:
    """Get or create the worker service singleton."""
    global _worker_service
    if _worker_service is None:
        _worker_service = WorkerService(config)
    return _worker_service


def reset_worker_service():
    """Reset the worker service (for testing or new research session)."""
    global _worker_service
    if _worker_service:
        _worker_service.reset_metrics()
    _worker_service = None
