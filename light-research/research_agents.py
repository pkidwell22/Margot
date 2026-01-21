"""
Light Research V2 - Research Agents

Components for query planning and subtopic research:
- ResearchConfig: Configuration settings
- ResearchPlanner: Decomposes queries into subtopics
- SubtopicResearcher: Researches individual subtopics
- ResearchCoordinator: Orchestrates planning + parallel research
"""

import asyncio
import logging
import re
import json
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional
from urllib.parse import urlparse

try:
    from .models import (
        ResearchPhase,
        ResearchPlan,
        ResearchState,
        ResearchEvent,
        Source,
        Subtopic,
        SubtopicFindings,
        create_planning_started_event,
        create_planning_complete_event,
        create_subtopic_started_event,
        create_subtopic_complete_event,
    )
except ImportError:
    # Direct import for testing
    from models import (
        ResearchPhase,
        ResearchPlan,
        ResearchState,
        ResearchEvent,
        Source,
        Subtopic,
        SubtopicFindings,
        create_planning_started_event,
        create_planning_complete_event,
        create_subtopic_started_event,
        create_subtopic_complete_event,
    )

logger = logging.getLogger(__name__)


@dataclass
class ResearchConfig:
    """Configuration for research agents"""
    # Model settings - using Grok 4.1 Fast
    planner_model: str = "x-ai/grok-4.1-fast"
    researcher_model: str = "x-ai/grok-4.1-fast"

    # Planning settings
    max_subtopics: int = 4
    min_subtopics: int = 2

    # Search settings
    search_results_per_subtopic: int = 5
    max_urls_to_scrape: int = 3

    # Content settings
    max_content_length: int = 8000  # Max chars per scraped page
    max_facts_per_subtopic: int = 8

    # Concurrency settings
    max_concurrent_researchers: int = 4
    search_timeout: float = 30.0
    scrape_timeout: float = 30.0
    llm_timeout: float = 60.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "planner_model": self.planner_model,
            "researcher_model": self.researcher_model,
            "max_subtopics": self.max_subtopics,
            "search_results_per_subtopic": self.search_results_per_subtopic,
            "max_urls_to_scrape": self.max_urls_to_scrape,
        }


class ResearchPlanner:
    """
    Decomposes research queries into focused subtopics.

    Uses LLM to analyze the query and identify 2-4 distinct aspects
    that can be researched in parallel.
    """

    PLANNER_PROMPT = """You are a research query planner. Your job is to decompose a research query into focused subtopics that can be researched in parallel.

QUERY: {query}

Analyze this query and identify {min_subtopics}-{max_subtopics} distinct aspects or subtopics that would provide comprehensive coverage. Each subtopic should:
1. Be focused enough to research with a few web searches
2. Cover a different aspect of the main query
3. Together provide comprehensive coverage of the topic

For each subtopic, provide:
- A short title (2-5 words)
- A brief description of what to research
- 2-3 specific search queries to find relevant information

Respond in this exact JSON format:
{{
    "reasoning": "Brief explanation of how you decomposed the query",
    "subtopics": [
        {{
            "id": "subtopic_1",
            "title": "Short title",
            "description": "What to research for this subtopic",
            "search_queries": ["query 1", "query 2"],
            "priority": 1
        }}
    ]
}}

IMPORTANT: Return ONLY the JSON, no other text."""

    def __init__(self, llm_service, config: ResearchConfig):
        self.llm = llm_service
        self.config = config

    async def create_plan(self, query: str) -> ResearchPlan:
        """
        Decompose a query into a research plan with subtopics.

        Args:
            query: The research query to decompose

        Returns:
            ResearchPlan with subtopics for parallel research
        """
        logger.info(f"[PLANNER] Creating plan for: {query[:100]}...")

        prompt = self.PLANNER_PROMPT.format(
            query=query,
            min_subtopics=self.config.min_subtopics,
            max_subtopics=self.config.max_subtopics,
        )

        messages = [
            {"role": "system", "content": "You are a research planning assistant. Always respond with valid JSON."},
            {"role": "user", "content": prompt},
        ]

        try:
            response = await self.llm.get_completion(
                messages=messages,
                model=self.config.planner_model,
                temperature=0.3,
                max_tokens=2000,
            )

            content = response.get("content", "")
            plan_data = self._parse_plan_response(content)

            # Create subtopics from parsed data
            subtopics = []
            for i, st_data in enumerate(plan_data.get("subtopics", [])):
                subtopic = Subtopic(
                    id=st_data.get("id", f"subtopic_{i+1}"),
                    title=st_data.get("title", f"Subtopic {i+1}"),
                    description=st_data.get("description", ""),
                    search_queries=st_data.get("search_queries", [query]),
                    priority=st_data.get("priority", i + 1),
                )
                subtopics.append(subtopic)

            # Ensure we have at least min_subtopics
            if len(subtopics) < self.config.min_subtopics:
                logger.warning(f"[PLANNER] Only got {len(subtopics)} subtopics, adding fallback")
                subtopics.append(Subtopic(
                    id=f"subtopic_{len(subtopics)+1}",
                    title="General Overview",
                    description=f"General information about: {query}",
                    search_queries=[query],
                    priority=len(subtopics) + 1,
                ))

            # Limit to max_subtopics
            subtopics = subtopics[:self.config.max_subtopics]

            plan = ResearchPlan(
                query=query,
                subtopics=subtopics,
                reasoning=plan_data.get("reasoning", ""),
            )

            logger.info(f"[PLANNER] Created plan with {len(subtopics)} subtopics")
            return plan

        except Exception as e:
            logger.error(f"[PLANNER] Error creating plan: {e}")
            # Return fallback plan with single subtopic
            return ResearchPlan(
                query=query,
                subtopics=[
                    Subtopic(
                        id="subtopic_1",
                        title="General Research",
                        description=query,
                        search_queries=[query],
                        priority=1,
                    )
                ],
                reasoning=f"Fallback plan due to error: {str(e)}",
            )

    def _parse_plan_response(self, content: str) -> Dict[str, Any]:
        """Parse LLM response to extract plan JSON"""
        # Try to extract JSON from response
        try:
            # First try direct parse
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        # Try to find JSON in markdown code block
        json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', content, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass

        # Try to find any JSON object in content
        json_match = re.search(r'\{.*\}', content, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass

        logger.warning("[PLANNER] Could not parse JSON from response")
        return {"subtopics": [], "reasoning": "Failed to parse response"}


class SubtopicResearcher:
    """
    Researches a single subtopic using web search and content extraction.

    Process:
    1. Execute search queries for the subtopic
    2. Scrape top URLs for content
    3. Extract key facts and analysis using LLM
    """

    EXTRACTION_PROMPT = """You are a research analyst extracting key information from web sources.

RESEARCH TOPIC: {subtopic_title}
DESCRIPTION: {subtopic_description}

WEB CONTENT:
{content}

Based on the web content above, extract:
1. Key facts relevant to the research topic (cite sources using [N] notation where N is the source number)
2. A brief summary of findings
3. Your analysis of the information quality and relevance

Respond in this exact JSON format:
{{
    "key_facts": [
        "Fact 1 with citation [1]",
        "Fact 2 with citation [2]"
    ],
    "summary": "Brief summary of findings from this subtopic",
    "analysis": "Analysis of information quality and relevance",
    "confidence": 0.8
}}

IMPORTANT:
- Include [N] citations for each fact
- Return ONLY the JSON, no other text
- Confidence should be 0.0-1.0 based on source quality"""

    def __init__(self, llm_service, firecrawl_service, config: ResearchConfig):
        self.llm = llm_service
        self.firecrawl = firecrawl_service
        self.config = config

    async def research_subtopic(self, subtopic: Subtopic) -> SubtopicFindings:
        """
        Research a single subtopic.

        Args:
            subtopic: The subtopic to research

        Returns:
            SubtopicFindings with sources, facts, and analysis
        """
        logger.info(f"[RESEARCHER] Starting research: {subtopic.title}")

        sources: List[Source] = []
        urls_to_scrape: List[str] = []

        # Step 1: Execute search queries
        for query in subtopic.search_queries[:2]:  # Limit to first 2 queries
            try:
                search_result = await self.firecrawl.search_web(
                    query=query,
                    num_results=self.config.search_results_per_subtopic,
                )

                if search_result.get("success"):
                    for result in search_result.get("results", []):
                        url = result.get("url", "")
                        if url and url not in urls_to_scrape:
                            urls_to_scrape.append(url)
                            sources.append(Source(
                                url=url,
                                title=result.get("title", ""),
                                snippet=result.get("snippet", ""),
                                domain=self._extract_domain(url),
                                confidence_score=result.get("metadata", {}).get("confidence_score", 0.5),
                            ))
                else:
                    logger.warning(f"[RESEARCHER] Search failed for query: {query}")

            except Exception as e:
                logger.error(f"[RESEARCHER] Search error: {e}")

        if not sources:
            logger.warning(f"[RESEARCHER] No sources found for: {subtopic.title}")
            return SubtopicFindings(
                subtopic=subtopic,
                sources=[],
                key_facts=[],
                summary="No sources found for this subtopic.",
                analysis="Unable to gather information due to search failures.",
                confidence=0.0,
                error="No sources found",
            )

        # Step 2: Scrape top URLs for content
        scraped_content = []
        urls_to_scrape = urls_to_scrape[:self.config.max_urls_to_scrape]

        scrape_tasks = [
            self._scrape_url_safe(url, idx + 1)
            for idx, url in enumerate(urls_to_scrape)
        ]
        scrape_results = await asyncio.gather(*scrape_tasks, return_exceptions=True)

        for idx, result in enumerate(scrape_results):
            if isinstance(result, Exception):
                logger.warning(f"[RESEARCHER] Scrape failed: {result}")
                continue
            if result and result.get("content"):
                scraped_content.append({
                    "source_num": idx + 1,
                    "title": result.get("title", ""),
                    "content": result["content"][:self.config.max_content_length],
                })
                # Update source with scraped content
                if idx < len(sources):
                    sources[idx].content = result["content"][:self.config.max_content_length]

        # Step 3: Extract facts using LLM
        if scraped_content:
            findings = await self._extract_facts(subtopic, scraped_content, sources)
        else:
            # Fall back to using snippets if scraping failed
            snippet_content = [
                {"source_num": i + 1, "title": s.title, "content": s.snippet}
                for i, s in enumerate(sources) if s.snippet
            ]
            if snippet_content:
                findings = await self._extract_facts(subtopic, snippet_content, sources)
            else:
                findings = SubtopicFindings(
                    subtopic=subtopic,
                    sources=sources,
                    key_facts=[],
                    summary="Unable to extract content from sources.",
                    analysis="Scraping and extraction failed.",
                    confidence=0.2,
                )

        # Ensure sources are attached
        findings.sources = sources[:self.config.search_results_per_subtopic]

        logger.info(
            f"[RESEARCHER] Completed: {subtopic.title} - "
            f"{len(findings.sources)} sources, {len(findings.key_facts)} facts"
        )

        return findings

    async def _scrape_url_safe(self, url: str, source_num: int) -> Optional[Dict[str, Any]]:
        """Safely scrape a URL with timeout handling"""
        try:
            result = await asyncio.wait_for(
                self.firecrawl.scrape_url(url),
                timeout=self.config.scrape_timeout,
            )

            if result.get("success") and result.get("markdown"):
                return {
                    "title": result.get("title", url),
                    "content": result["markdown"],
                    "source_num": source_num,
                }
            return None

        except asyncio.TimeoutError:
            logger.warning(f"[RESEARCHER] Scrape timeout: {url}")
            return None
        except Exception as e:
            logger.warning(f"[RESEARCHER] Scrape error for {url}: {e}")
            return None

    async def _extract_facts(
        self,
        subtopic: Subtopic,
        content_list: List[Dict[str, Any]],
        sources: List[Source],
    ) -> SubtopicFindings:
        """Extract key facts from scraped content using LLM"""

        # Format content for LLM
        formatted_content = []
        for item in content_list:
            formatted_content.append(
                f"[{item['source_num']}] {item['title']}\n{item['content'][:2000]}"
            )
        content_str = "\n\n---\n\n".join(formatted_content)

        prompt = self.EXTRACTION_PROMPT.format(
            subtopic_title=subtopic.title,
            subtopic_description=subtopic.description,
            content=content_str,
        )

        messages = [
            {"role": "system", "content": "You are a research analyst. Always respond with valid JSON."},
            {"role": "user", "content": prompt},
        ]

        try:
            response = await self.llm.get_completion(
                messages=messages,
                model=self.config.researcher_model,
                temperature=0.3,
                max_tokens=2000,
            )

            content = response.get("content", "")
            extracted = self._parse_extraction_response(content)

            return SubtopicFindings(
                subtopic=subtopic,
                sources=sources,
                key_facts=extracted.get("key_facts", [])[:self.config.max_facts_per_subtopic],
                summary=extracted.get("summary", ""),
                analysis=extracted.get("analysis", ""),
                confidence=extracted.get("confidence", 0.5),
            )

        except Exception as e:
            logger.error(f"[RESEARCHER] Extraction error: {e}")
            return SubtopicFindings(
                subtopic=subtopic,
                sources=sources,
                key_facts=[],
                summary="Error extracting information from sources.",
                analysis=f"Extraction failed: {str(e)}",
                confidence=0.0,
                error=str(e),
            )

    def _parse_extraction_response(self, content: str) -> Dict[str, Any]:
        """Parse LLM extraction response"""
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        # Try to find JSON in markdown code block
        json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', content, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass

        # Try to find any JSON object
        json_match = re.search(r'\{.*\}', content, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass

        logger.warning("[RESEARCHER] Could not parse extraction response")
        return {"key_facts": [], "summary": "", "analysis": "", "confidence": 0.0}

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL"""
        try:
            parsed = urlparse(url)
            return parsed.netloc.replace("www.", "")
        except Exception:
            return ""


class ResearchCoordinator:
    """
    Orchestrates the planning and parallel research phases.

    Coordinates:
    1. Query planning (decomposition into subtopics)
    2. Parallel subtopic research
    3. Progress event emission
    """

    def __init__(self, llm_service, firecrawl_service, config: ResearchConfig):
        self.llm = llm_service
        self.firecrawl = firecrawl_service
        self.config = config
        self.planner = ResearchPlanner(llm_service, config)

    async def plan_and_research(
        self,
        query: str,
        state: ResearchState,
        emit_event: Optional[Callable[[ResearchEvent], Awaitable[None]]] = None,
    ) -> List[SubtopicFindings]:
        """
        Plan and execute research for a query.

        Args:
            query: Research query
            state: Research state to update
            emit_event: Optional callback for progress events

        Returns:
            List of SubtopicFindings from all researchers
        """
        # Helper to emit events
        async def emit(event: ResearchEvent):
            if emit_event:
                await emit_event(event)

        # Track cumulative stats
        cumulative_sources = 0
        cumulative_facts = 0

        # Phase 1: Planning
        await emit(create_planning_started_event())
        state.start_planning()

        plan = await self.planner.create_plan(query)
        state.set_plan(plan)

        await emit(create_planning_complete_event(plan))
        logger.info(f"[COORDINATOR] Plan created with {len(plan.subtopics)} subtopics")

        # Phase 2: Parallel Research
        findings: List[SubtopicFindings] = []
        total_subtopics = len(plan.subtopics)

        # Create researchers for each subtopic
        async def research_subtopic_with_events(
            subtopic: Subtopic,
            index: int,
        ) -> SubtopicFindings:
            nonlocal cumulative_sources, cumulative_facts

            # Emit start event
            await emit(create_subtopic_started_event(
                subtopic=subtopic,
                index=index,
                total=total_subtopics,
                cumulative_sources=cumulative_sources,
                cumulative_facts=cumulative_facts,
            ))

            # Research the subtopic
            researcher = SubtopicResearcher(self.llm, self.firecrawl, self.config)
            finding = await researcher.research_subtopic(subtopic)

            # Update cumulative stats
            cumulative_sources += finding.source_count
            cumulative_facts += finding.fact_count

            # Emit completion event
            await emit(create_subtopic_complete_event(
                finding=finding,
                index=index,
                total=total_subtopics,
                cumulative_sources=cumulative_sources,
                cumulative_facts=cumulative_facts,
            ))

            return finding

        # Execute research with concurrency limit
        semaphore = asyncio.Semaphore(self.config.max_concurrent_researchers)

        async def bounded_research(subtopic: Subtopic, index: int) -> SubtopicFindings:
            async with semaphore:
                return await research_subtopic_with_events(subtopic, index)

        # Run all research tasks
        tasks = [
            bounded_research(subtopic, idx)
            for idx, subtopic in enumerate(plan.subtopics)
        ]
        findings = await asyncio.gather(*tasks, return_exceptions=True)

        # Filter out exceptions and log errors
        valid_findings = []
        for idx, finding in enumerate(findings):
            if isinstance(finding, Exception):
                logger.error(f"[COORDINATOR] Subtopic {idx} failed: {finding}")
                # Create error finding
                valid_findings.append(SubtopicFindings(
                    subtopic=plan.subtopics[idx],
                    error=str(finding),
                ))
            else:
                valid_findings.append(finding)
                state.add_finding(finding)

        logger.info(
            f"[COORDINATOR] Research complete: {len(valid_findings)} subtopics, "
            f"{cumulative_sources} sources, {cumulative_facts} facts"
        )

        return valid_findings


# Factory functions

def create_research_planner(llm_service, config: ResearchConfig) -> ResearchPlanner:
    """Create a ResearchPlanner instance"""
    return ResearchPlanner(llm_service, config)


def create_subtopic_researcher(
    llm_service,
    firecrawl_service,
    config: ResearchConfig,
) -> SubtopicResearcher:
    """Create a SubtopicResearcher instance"""
    return SubtopicResearcher(llm_service, firecrawl_service, config)


def create_research_coordinator(
    llm_service,
    firecrawl_service,
    config: ResearchConfig,
) -> ResearchCoordinator:
    """Create a ResearchCoordinator instance"""
    return ResearchCoordinator(llm_service, firecrawl_service, config)
