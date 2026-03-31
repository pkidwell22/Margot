"""
Deep Research V2 - Unified Researcher Agent

A single researcher agent class that can be instantiated with any of the 4 models.
Each instance performs complete, independent research on its assigned angle,
following a structured 5-phase methodology.
"""

import asyncio
import json
import logging
import re
import time
from typing import Any, Optional, List, Callable, Awaitable, Dict
from datetime import datetime

from app.services.llm_service import get_llm_service
from app.services.deep_research_v2.config import RESEARCHER_CONFIGS, ResearcherConfig
from app.services.deep_research_v2.models import (
    AngleAssignment,
    ResearchReport,
    SearchRecord,
    Source,
    Finding,
    CrossReference,
    AgentSummary,
    SearchType,
    ConfidenceLevel,
)
from app.services.deep_research_v2.prompt_manager import load_prompt
from app.services.deep_research_v2.tool_access import (
    ReadOnlyToolFilter,
    ToolExecutionGuard,
)
from app.services.deep_research_v2.search_strategy import (
    SearchStrategyManager,
    ValidationResult,
)
from app.services.deep_research_v2.insight_generator import InsightGenerator
from app.services.deep_research_v2.source_assessor import SourceAssessor
from app.services.deep_research_v2.worker_service import (
    get_worker_service,
    WorkerService,
    WORKER_CONFIG,
)

logger = logging.getLogger(__name__)


class ResearcherAgent:
    """
    Independent researcher that performs complete research on an assigned angle.

    Each instance:
    - Receives an angle assignment from Margot
    - Performs 5-12 searches following 5-phase methodology
    - Produces a complete 500-1500 word report
    - Tracks sources with credibility ratings
    """

    def __init__(
        self,
        agent_id: int,  # 1-4
        config: ResearcherConfig,
        angle: AngleAssignment,
        user_id: str,
        connection_id: Optional[str] = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ):
        """
        Initialize a researcher agent.

        Args:
            agent_id: Agent number (1-4)
            config: ResearcherConfig with model, timeouts, etc.
            angle: The angle assignment to research
            user_id: User ID for tool authorization
            connection_id: Optional Google Cloud connection ID
            emit_event: Optional callback to emit SSE events
        """
        self.agent_id = agent_id
        self.config = config
        self.angle = angle
        self.user_id = user_id
        self.connection_id = connection_id
        self.emit_event = emit_event

        # LLM service
        self.llm_service = get_llm_service()

        # Tool access control (DRP3-003)
        self.tool_filter = ReadOnlyToolFilter()
        self.tool_guard = ToolExecutionGuard(self.tool_filter)

        # Research methodology components (DRP3-004)
        self.search_manager = SearchStrategyManager()
        self.insight_generator = InsightGenerator()
        self.source_assessor = SourceAssessor()

        # Worker for content compression (reduces token costs by 70-85%)
        self.worker: Optional[WorkerService] = None
        if WORKER_CONFIG.enabled:
            self.worker = get_worker_service()
            logger.info(
                f"[AGENT-{agent_id}] Worker compression enabled (model: {WORKER_CONFIG.model})"
            )

        # Log available tools
        stats = self.tool_filter.get_statistics()
        logger.info(
            f"[AGENT-{agent_id}] Initialized with {stats['total_allowed']} read-only tools "
            f"({stats['total_blocked']} blocked)"
        )

        # Research state
        self.searches_performed: List[SearchRecord] = []
        self.sources_found: List[Source] = []
        self.findings: List[Finding] = []
        self.tool_calls_made = 0
        self.criticism_search_completed = False

        # Collected images from search results (for essay generation)
        self.collected_images: List[Dict[str, Any]] = []

        # Round 2 tracking
        self._round1_search_count = 0  # Set after Round 1 completes

        # Build system prompt
        self.system_prompt = self._build_system_prompt()

    def _build_system_prompt(self) -> str:
        """Build system prompt with angle-specific details."""
        try:
            base_prompt = load_prompt("researcher")
        except FileNotFoundError:
            logger.warning("Researcher prompt not found, using inline prompt")
            base_prompt = self._get_inline_prompt()

        # Format key questions
        key_questions = "\n".join(f"- {q}" for q in self.angle.key_questions)

        # Format suggested search types
        search_types = ", ".join(self.angle.suggested_search_types)

        # Replace placeholders
        prompt = base_prompt.replace("{angle_title}", self.angle.title)
        prompt = prompt.replace("{angle_description}", self.angle.description)
        prompt = prompt.replace("{key_questions}", key_questions)
        prompt = prompt.replace("{suggested_search_types}", search_types)

        return prompt

    def _get_inline_prompt(self) -> str:
        """Fallback inline prompt if file not found."""
        return f"""# Independent Research Agent

You are a research agent investigating: {self.angle.title}

{self.angle.description}

Key Questions:
{chr(10).join(f"- {q}" for q in self.angle.key_questions)}

## Requirements
- Perform 5-12 web searches
- At least 1 search MUST be for criticism/counterarguments
- Rate source credibility (Tier 1-4)
- Produce a 500-1500 word report

## Report Format
Include: Executive Summary, Findings (with evidence & confidence), Contradictions, Information Gaps, Novel Insights, Sources with credibility tiers.
"""

    def get_available_tools(self) -> List[dict]:
        """
        Return available read-only tools for this agent.

        Uses the ReadOnlyToolFilter to filter the full tool set to only
        allow read operations. This prevents research agents from making
        any modifications during research.
        """
        try:
            # Try to get full tool definitions from MCP
            from app.mcp.tool_definitions import get_all_tool_definitions

            all_tools = get_all_tool_definitions(
                include_web=True,
                include_google_cloud=True,
                include_github=True,
                include_desktop_commander=True,
                include_memory=True,
            )

            # Filter to read-only tools
            filtered_tools = self.tool_filter.filter_tools(all_tools)
            return filtered_tools

        except ImportError:
            logger.warning("MCP tool definitions not available, using basic web tools")

        # Fallback: Basic web search and fetch tools
        return [
            {
                "type": "function",
                "function": {
                    "name": "web_search",
                    "description": "Search the web for information. Returns search results with titles, URLs, and snippets.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "The search query",
                            }
                        },
                        "required": ["query"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "web_fetch",
                    "description": "Fetch and read the content of a webpage. Use this to get detailed information from a specific URL.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "url": {"type": "string", "description": "The URL to fetch"}
                        },
                        "required": ["url"],
                    },
                },
            },
        ]

    async def execute_tool(self, tool_name: str, arguments: dict) -> Any:
        """
        Execute a tool call with read-only guard.

        Uses ToolExecutionGuard for defense-in-depth - even if a blocked
        tool somehow makes it through the filter, it will be blocked here.
        """
        from app.mcp.tool_router import execute_tool

        # Guard check - block write operations
        if not self.tool_filter.is_allowed(tool_name):
            reason = self.tool_filter.get_blocked_reason(tool_name)
            logger.warning(
                f"[AGENT-{self.agent_id}] Blocked tool '{tool_name}': {reason}"
            )
            return {
                "error": f"Tool '{tool_name}' is not available for research. Reason: {reason}"
            }

        self.tool_calls_made += 1

        # Define all search-type tools (web + knowledge sources + fetch)
        SEARCH_TOOLS = {
            "web_search",
            "web_fetch",
            "lookup_wikipedia",
            "search_arxiv",
            "search_pubmed",
            "search_stackexchange",
        }

        try:
            result = await execute_tool(
                tool_name=tool_name,
                arguments=arguments,
                user_id=self.user_id,
                connection_id=self.connection_id,
            )

            # Track ALL search-type tools (web + knowledge sources)
            if tool_name in SEARCH_TOOLS:
                # web_fetch uses "url" instead of "query"
                query = arguments.get("query") or arguments.get("url", "")
                search_type = self._classify_search_type(query)
                strategy_type = self._classify_strategy_type(query)

                if search_type == SearchType.CRITICISM:
                    self.criticism_search_completed = True

                # Get result count before potential compression
                result_count = 0
                if isinstance(result, list):
                    result_count = len(result)
                elif isinstance(result, dict) and "data" in result:
                    result_count = len(result.get("data", []))
                elif isinstance(result, dict) and "results" in result:
                    result_count = len(result.get("results", []))

                self.searches_performed.append(
                    SearchRecord(
                        query=query,
                        search_type=search_type,
                        phase=self._estimate_phase(),
                        results_count=result_count,
                        strategy_type=strategy_type,  # DRP3-004
                        tool_name=tool_name,  # Track which tool was used
                    )
                )

                # Emit search event for ALL search tools (not just web_search)
                if self.emit_event:
                    total_sources = sum(
                        s.results_count for s in self.searches_performed
                    )
                    await self.emit_event(
                        {
                            "type": "deep_v2_agent_search",
                            "agent_id": self.agent_id,
                            "query": query,
                            "tool": tool_name,
                            "search_count": len(self.searches_performed),
                            "source_count": total_sources,
                        }
                    )

                # Collect images from search results (for essay generation)
                if isinstance(result, dict) and result.get("images"):
                    for img in result["images"][:3]:  # Max 3 per search
                        img_url = (
                            img.get("imageUrl") or img.get("url") or img.get("src")
                        )
                        if img_url and img_url.startswith("http"):
                            self.collected_images.append(
                                {
                                    "url": img_url,
                                    "alt": img.get("title") or img.get("alt", ""),
                                    "source_url": img.get("sourceUrl")
                                    or img.get("url", ""),
                                    "source_title": img.get("title", ""),
                                    "width": img.get("imageWidth"),
                                    "height": img.get("imageHeight"),
                                }
                            )
                    if self.collected_images:
                        logger.debug(
                            f"[AGENT-{self.agent_id}] Collected {len(result['images'][:3])} images "
                            f"(total: {len(self.collected_images)})"
                        )

                # Compress ALL search tool results using worker (70-85% token savings)
                # This includes: web_search, lookup_wikipedia, search_arxiv,
                # search_pubmed, search_stackexchange
                if self.worker and result and tool_name in SEARCH_TOOLS:
                    result = await self._compress_search_results(
                        result, query, tool_name
                    )

            return result

        except Exception as e:
            logger.error(f"[AGENT-{self.agent_id}] Tool error {tool_name}: {e}")
            return {"error": str(e)}

    def _classify_search_type(self, query: str) -> SearchType:
        """Classify a search query by type using search strategy patterns."""
        query_lower = query.lower()

        # Critical/criticism keywords (highest priority)
        criticism_keywords = [
            "criticism",
            "critique",
            "problems with",
            "issues with",
            "arguments against",
            "drawbacks",
            "limitations",
            "failures",
            "controversy",
            "debate",
            "opposition",
            "skeptic",
            "wrong",
        ]
        if any(kw in query_lower for kw in criticism_keywords):
            return SearchType.CRITICISM

        # Verification keywords
        verification_keywords = ["verify", "confirm", "fact check", "true or false"]
        if any(kw in query_lower for kw in verification_keywords):
            return SearchType.VERIFICATION

        # Estimate based on search count (phase-based)
        count = len(self.searches_performed)
        if count < 4:
            return SearchType.BROAD
        elif count < 8:
            return SearchType.DEEP
        else:
            return SearchType.VERIFICATION

    def _classify_strategy_type(self, query: str) -> str:
        """Classify search query into strategy category for tracking."""
        query_lower = query.lower()

        # Map query content to strategy types
        if any(
            kw in query_lower
            for kw in ["criticism", "problems", "against", "wrong", "failures"]
        ):
            return "critical"
        if any(
            kw in query_lower
            for kw in ["definition", "what is", "explained", "overview"]
        ):
            return "definitional"
        if any(
            kw in query_lower
            for kw in ["history", "evolution", "timeline", "2024", "2025", "future"]
        ):
            return "temporal"
        if any(
            kw in query_lower
            for kw in ["site:edu", "site:gov", "academic", "peer reviewed", "journal"]
        ):
            return "expert"
        if any(
            kw in query_lower
            for kw in ["vs", "compared", "pros cons", "advantages", "disadvantages"]
        ):
            return "comparative"
        if any(
            kw in query_lower
            for kw in [
                "data",
                "statistics",
                "research",
                "study",
                "evidence",
                "empirical",
            ]
        ):
            return "evidential"
        if any(
            kw in query_lower
            for kw in ["perspective", "view", "benefits", "opposes", "stakeholder"]
        ):
            return "stakeholder"

        return "general"

    def validate_research_coverage(self) -> ValidationResult:
        """Validate that research meets quality requirements."""
        return self.search_manager.validate_search_coverage(self.searches_performed)

    def get_methodology_guidance(self) -> str:
        """Get combined methodology guidance for prompts."""
        strategy_guidance = self.search_manager.get_strategy_prompt_guidance()
        insight_guidance = self.insight_generator.format_technique_summary()
        source_guidance = self.source_assessor.format_tier_guidance()

        return f"""
{strategy_guidance}

{insight_guidance}

{source_guidance}
""".strip()

    def _estimate_phase(self) -> int:
        """Estimate current research phase based on progress."""
        search_count = len(self.searches_performed)
        if search_count == 0:
            return 1  # Scope definition
        elif search_count < 4:
            return 2  # Broad discovery
        elif search_count < 8:
            return 3  # Deep dive
        elif search_count < 11:
            return 4  # Verification & critique
        else:
            return 5  # Synthesis

    async def _compress_search_results(
        self, result: Any, query: str, tool_name: str = "web_search"
    ) -> Any:
        """
        Compress search results using the worker service.

        This reduces token costs by 70-85% by extracting structured snippets
        from raw web pages and knowledge source results before the researcher
        agent processes them.

        Args:
            result: Raw search results (list or dict with "data" key)
            query: The search query (used as context for compression)
            tool_name: The tool that produced these results (for source-specific handling)

        Returns:
            Compressed results in the same format as input
        """
        if not self.worker:
            return result

        try:
            # Handle different result formats
            if isinstance(result, list):
                items = result
            elif isinstance(result, dict) and "data" in result:
                items = result.get("data", [])
            else:
                # Unknown format, return as-is
                return result

            if not items:
                return result

            # Build query context from angle
            query_context = f"{self.angle.title}: {self.angle.description}"

            logger.info(
                f"[AGENT-{self.agent_id}] Compressing {len(items)} {tool_name} results with worker"
            )

            # Compress all results in parallel
            compressed_sources = await self.worker.compress_web_results_batch(
                results=items,
                query_context=query_context,
                source_type=tool_name,
            )

            # Convert back to dict format for the agent
            compressed_items = [cs.to_dict() for cs in compressed_sources]

            # Log compression metrics
            metrics = self.worker.get_metrics()
            if metrics["total_compressions"] > 0:
                logger.info(
                    f"[AGENT-{self.agent_id}] Worker compression: "
                    f"{metrics['total_compressions']} items, "
                    f"{metrics['compression_ratio']:.1%} size, "
                    f"{metrics['chars_saved']:,} chars saved"
                )

            # Mark as already-processed so the context launderer skips re-summarization
            from app.services.context_launderer import mark_as_processed

            # Return in same format as input
            if isinstance(result, list):
                marked = {"data": compressed_items}
                return mark_as_processed(marked)
            else:
                result["data"] = compressed_items
                result["compressed"] = True
                return mark_as_processed(result)

        except Exception as e:
            logger.warning(
                f"[AGENT-{self.agent_id}] Worker compression failed, using raw results: {e}"
            )
            return result

    async def research(self) -> ResearchReport:
        """
        Execute full research methodology and produce report.

        Returns:
            ResearchReport with findings, sources, and analysis
        """
        start_time = time.time()

        logger.info(
            f"[AGENT-{self.agent_id}] Starting research on: {self.angle.title} "
            f"(model: {self.config.model})"
        )

        # Emit start event
        if self.emit_event:
            await self.emit_event(
                {
                    "type": "deep_v2_agent_started",
                    "agent_id": self.agent_id,
                    "angle_title": self.angle.title,
                    "model": self.config.model,
                }
            )

        # Build initial messages
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": self._build_research_prompt()},
        ]

        # Get tools
        tools = self.get_available_tools()

        # ReAct loop
        iteration = 0
        max_iterations = 20  # Safety limit
        min_searches_before_stop = 5  # Must do at least this many searches

        while iteration < max_iterations:
            iteration += 1

            # Check timeout
            elapsed = time.time() - start_time
            if elapsed > self.config.timeout_seconds:
                logger.warning(
                    f"[AGENT-{self.agent_id}] Timeout reached ({elapsed:.1f}s)"
                )
                break

            try:
                # Force tool usage until minimum searches are done
                # This prevents models from skipping research
                search_count = len(self.searches_performed)
                if search_count < min_searches_before_stop:
                    current_tool_choice = "required"
                else:
                    current_tool_choice = "auto"

                # Call LLM with tools
                response = await self.llm_service.get_completion(
                    messages=messages,
                    model=self.config.model,
                    temperature=self.config.temperature,
                    tools=tools,
                    tool_choice=current_tool_choice,
                    max_tokens=8192,
                )

                # Check for tool calls
                if response.get("tool_calls"):
                    tool_calls = response["tool_calls"]

                    # Execute tools
                    tool_results = []
                    for tool_call in tool_calls:
                        try:
                            args = json.loads(tool_call.function.arguments)
                            result = await self.execute_tool(
                                tool_name=tool_call.function.name,
                                arguments=args,
                            )
                            # Note: SSE search events are now emitted in execute_tool() for ALL search tools

                            tool_results.append(
                                {
                                    "tool_call_id": tool_call.id,
                                    "name": tool_call.function.name,
                                    "result": result,
                                }
                            )

                        except Exception as e:
                            logger.error(f"Tool execution error: {e}")
                            tool_results.append(
                                {
                                    "tool_call_id": tool_call.id,
                                    "name": tool_call.function.name,
                                    "result": {"error": str(e)},
                                }
                            )

                    # Add assistant message with tool calls
                    assistant_message: Dict[str, Any] = {
                        "role": "assistant",
                        "content": response.get("content", ""),
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.function.name,
                                    "arguments": tc.function.arguments,
                                },
                            }
                            for tc in tool_calls
                        ],
                    }
                    messages.append(assistant_message)

                    # Add tool results (processed through context launderer)
                    from app.services.context_launderer import get_context_launderer

                    _v2_cl = get_context_launderer()
                    for tr in tool_results:
                        _v2_laundered = await _v2_cl.process_for_llm(
                            tool_name=tr["name"],
                            raw_result=tr["result"],
                            source_context="deep_research_v2",
                            max_output_chars=15000,
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tr["tool_call_id"],
                                "content": _v2_laundered.content,
                            }
                        )

                else:
                    # No tool calls from model
                    search_count = len(self.searches_performed)

                    if search_count < min_searches_before_stop:
                        # Force model to use tools - it hasn't done enough research
                        logger.warning(
                            f"[AGENT-{self.agent_id}] Model returned no tool calls with only "
                            f"{search_count} searches. Prompting for more research."
                        )
                        messages.append(
                            {
                                "role": "assistant",
                                "content": response.get("content", ""),
                            }
                        )
                        messages.append(
                            {
                                "role": "user",
                                "content": f"You have only performed {search_count} searches so far. "
                                f"You MUST use the web_search tool to continue researching. "
                                f"Perform more searches to gather sufficient evidence before writing your report. "
                                f"Minimum required: {min_searches_before_stop} searches.",
                            }
                        )
                        continue

                    # Agent has done enough research
                    logger.info(
                        f"[AGENT-{self.agent_id}] Research complete "
                        f"({search_count} searches)"
                    )
                    break

            except Exception as e:
                logger.error(f"[AGENT-{self.agent_id}] LLM error: {e}")
                break

        # Get final report from LLM
        report = await self._generate_report(messages, start_time)

        # Track Round 1 search count for Round 2
        self._round1_search_count = len(self.searches_performed)

        # Emit complete event
        if self.emit_event:
            await self.emit_event(
                {
                    "type": "deep_v2_agent_complete",
                    "agent_id": self.agent_id,
                    "searches": len(self.searches_performed),
                    "word_count": report.word_count,
                    "sources": len(report.sources),
                }
            )

        return report

    def _build_research_prompt(self) -> str:
        """Build the initial user prompt for research."""
        return f"""Begin your research on: **{self.angle.title}**

{self.angle.description}

Remember:
1. Follow the 5-phase methodology
2. Perform 5-12 searches total
3. At least ONE search MUST look for criticism/counterarguments
4. Rate each source's credibility (Tier 1-4)
5. Produce a 500-1500 word report at the end

Start with Phase 1 (Scope Definition), then proceed through the phases.
"""

    async def _generate_report(
        self, messages: List[Dict[str, Any]], start_time: float
    ) -> ResearchReport:
        """Generate the final research report with streaming."""

        logger.info(f"[AGENT-{self.agent_id}] === STARTING REPORT GENERATION ===")
        logger.info(
            f"[AGENT-{self.agent_id}] emit_event callback present: {self.emit_event is not None}"
        )

        # Ask LLM to produce final report
        report_prompt = """Now produce your final research report following the exact format specified in your system prompt.

Include:
- Executive Summary (2-3 sentences)
- Key Questions Investigated
- Findings (3-5 with evidence, confidence, implications)
- Contradictions & Debates
- Information Gaps
- Novel Insights
- Sources with credibility tiers

End with Research Statistics showing total searches, phases completed, sources by tier, criticism search status, and word count.

Output the complete markdown report now."""

        messages.append({"role": "user", "content": report_prompt})

        try:
            raw_report = ""
            chunk_buffer = ""
            CHUNK_SIZE = 80  # Characters to buffer before emitting

            logger.info(
                f"[AGENT-{self.agent_id}] Starting LLM stream for report (model: {self.config.model})"
            )
            chunk_count = 0

            # Stream the report generation
            async for chunk in self.llm_service.stream_completion(
                messages=messages,
                model=self.config.model,
                temperature=0.3,  # Lower temperature for report
                max_tokens=8192,
            ):
                chunk_count += 1
                raw_report += chunk
                chunk_buffer += chunk

                # Log first chunk and every 50th chunk
                if chunk_count == 1 or chunk_count % 50 == 0:
                    logger.info(
                        f"[AGENT-{self.agent_id}] Stream chunk #{chunk_count}: {len(chunk)} chars"
                    )

                # Emit chunk event when buffer is full
                if len(chunk_buffer) >= CHUNK_SIZE:
                    if self.emit_event:
                        logger.info(
                            f"[AGENT-{self.agent_id}] REPORT CHUNK: {len(chunk_buffer)} chars (total: {len(raw_report)})"
                        )
                        await self.emit_event(
                            {
                                "type": "deep_v2_agent_report_chunk",
                                "agent_id": self.agent_id,
                                "chunk": chunk_buffer,
                                "total_length": len(raw_report),
                            }
                        )
                    else:
                        logger.warning(
                            f"[AGENT-{self.agent_id}] Report chunk DROPPED (no emit_event): {len(chunk_buffer)} chars"
                        )
                    chunk_buffer = ""

            logger.info(
                f"[AGENT-{self.agent_id}] Stream complete: {chunk_count} total chunks, {len(raw_report)} total chars"
            )

            # Emit any remaining buffer
            if chunk_buffer:
                if self.emit_event:
                    logger.info(
                        f"[AGENT-{self.agent_id}] FINAL REPORT CHUNK: {len(chunk_buffer)} chars (total: {len(raw_report)})"
                    )
                    await self.emit_event(
                        {
                            "type": "deep_v2_agent_report_chunk",
                            "agent_id": self.agent_id,
                            "chunk": chunk_buffer,
                            "total_length": len(raw_report),
                        }
                    )
                else:
                    logger.warning(
                        f"[AGENT-{self.agent_id}] Final report chunk DROPPED (no emit_event): {len(chunk_buffer)} chars"
                    )

        except Exception as e:
            logger.error(f"[AGENT-{self.agent_id}] Report generation error: {e}")
            raw_report = f"# Research Error\n\nFailed to generate report: {e}"

        # Parse the report
        report = self._parse_report(raw_report, start_time)

        return report

    def _parse_report(self, raw_report: str, start_time: float) -> ResearchReport:
        """Parse the raw markdown report into structured format."""

        # Count words
        word_count = len(raw_report.split())

        # Extract title
        title_match = re.search(r"^#\s+(.+?)(?:\n|$)", raw_report, re.MULTILINE)
        title = title_match.group(1) if title_match else f"{self.angle.title} Report"

        # Extract executive summary
        exec_match = re.search(
            r"##\s+Executive Summary\s*\n(.*?)(?=\n##|\Z)",
            raw_report,
            re.DOTALL | re.IGNORECASE,
        )
        executive_summary = exec_match.group(1).strip() if exec_match else ""

        # Extract sources section and parse
        sources = self._extract_sources(raw_report)

        # Extract findings
        findings = self._extract_findings(raw_report)

        # Extract contradictions
        contra_match = re.search(
            r"##\s+Contradictions.*?\n(.*?)(?=\n##|\Z)",
            raw_report,
            re.DOTALL | re.IGNORECASE,
        )
        contradictions = []
        if contra_match:
            for line in contra_match.group(1).strip().split("\n"):
                line = line.strip()
                if line.startswith("-") or line.startswith("*"):
                    contradictions.append(line[1:].strip())

        # Extract information gaps
        gaps_match = re.search(
            r"##\s+Information Gaps\s*\n(.*?)(?=\n##|\Z)",
            raw_report,
            re.DOTALL | re.IGNORECASE,
        )
        info_gaps = []
        if gaps_match:
            for line in gaps_match.group(1).strip().split("\n"):
                line = line.strip()
                if line.startswith("-") or line.startswith("*"):
                    info_gaps.append(line[1:].strip())

        # Extract novel insights
        insights_match = re.search(
            r"##\s+Novel Insights\s*\n(.*?)(?=\n##|\Z)",
            raw_report,
            re.DOTALL | re.IGNORECASE,
        )
        novel_insights = []
        if insights_match:
            for line in insights_match.group(1).strip().split("\n"):
                line = line.strip()
                if line.startswith("-") or line.startswith("*"):
                    novel_insights.append(line[1:].strip())

        execution_time = time.time() - start_time

        return ResearchReport(
            agent_id=self.agent_id,
            agent_model=self.config.model,
            angle_title=self.angle.title,
            angle_description=self.angle.description,
            title=title,
            executive_summary=executive_summary,
            key_questions=self.angle.key_questions,
            findings=findings,
            contradictions=contradictions,
            information_gaps=info_gaps,
            novel_insights=novel_insights,
            sources=sources,
            word_count=word_count,
            searches_performed=len(self.searches_performed),
            criticism_search_completed=self.criticism_search_completed,
            execution_time_seconds=execution_time,
            raw_report=raw_report,
        )

    def _extract_sources(self, raw_report: str) -> List[Source]:
        """Extract sources from the report."""
        sources = []

        # Find sources section - flexible header matching
        # Matches: ## Sources, ### Sources, **Sources**, Sources (standalone)
        # Also matches: References, Citations, Sources Used, Works Cited
        sources_match = re.search(
            r"(?:#{1,4}\s+|\*\*)?(?:Sources?|References|Citations?|Works\s+Cited)\*?\*?(?:\s+Used|\s+Consulted)?\s*:?\s*\n(.*?)(?=\n#{1,4}\s+[A-Z]|\n\*\*[A-Z]|---|\nResearch Statistics|\n\n#{1,4}|\Z)",
            raw_report,
            re.DOTALL | re.IGNORECASE,
        )

        if not sources_match:
            # Fallback: Try to find any section with URLs
            logger.debug(
                f"[AGENT-{self.agent_id}] No sources section found via regex, trying URL fallback"
            )
            # Extract all URLs with surrounding context
            url_matches = re.findall(
                r"(?:\d+\.|\-|\*)\s*\[?([^\]]*?)\]?\s*\(?https?://([^\s\)]+)\)?",
                raw_report,
            )
            for title, url_part in url_matches[:10]:  # Limit to 10 sources
                title = title.strip(" []()") or f"Source from {url_part.split('/')[0]}"
                sources.append(
                    Source(
                        url=f"https://{url_part}",
                        title=title[:200],
                        credibility_tier=3,
                    )
                )
            if sources:
                logger.info(
                    f"[AGENT-{self.agent_id}] Extracted {len(sources)} sources via URL fallback"
                )
            return sources

        sources_text = sources_match.group(1)
        logger.debug(
            f"[AGENT-{self.agent_id}] Found sources section: {len(sources_text)} chars"
        )

        # Parse numbered list or bullet list
        for line in sources_text.strip().split("\n"):
            line = line.strip()
            # Skip empty lines or lines that don't look like source entries
            if not line:
                continue
            # Accept: numbered (1. 2.), bullets (- *), or markdown links [
            if not (
                line[0].isdigit()
                or line.startswith("-")
                or line.startswith("*")
                or line.startswith("[")
            ):
                continue

            # Try to extract URL - handle both markdown links and bare URLs
            url_match = re.search(r"\((https?://[^\)]+)\)", line)
            if not url_match:
                url_match = re.search(r"(https?://[^\s\)]+)", line)
            url = url_match.group(1) if url_match else ""

            # Try to extract tier
            tier_match = re.search(r"Tier\s*(\d)", line, re.IGNORECASE)
            tier = int(tier_match.group(1)) if tier_match else 3

            # Get title (text before URL or tier)
            title = re.sub(r"^[\d\.\-\*\s]+", "", line)  # Remove number/bullet prefix
            title = re.sub(
                r"\[([^\]]+)\].*", r"\1", title
            )  # Extract markdown link text
            title = re.sub(r"\(https?://[^\)]+\)", "", title)  # Remove URL in parens
            title = re.sub(r"https?://[^\s]+", "", title)  # Remove bare URLs
            title = re.sub(
                r"-?\s*\*?\*?Tier\s*\d.*", "", title, flags=re.IGNORECASE
            )  # Remove tier
            title = title.strip(" -:*")

            if title and len(title) > 3:  # Require meaningful title
                sources.append(
                    Source(
                        url=url,
                        title=title[:200],  # Limit length
                        credibility_tier=tier,
                    )
                )

        logger.info(
            f"[AGENT-{self.agent_id}] Extracted {len(sources)} sources from report"
        )
        return sources

    def _extract_findings(self, raw_report: str) -> List[Finding]:
        """Extract findings from the report."""
        findings = []

        # Find findings section - flexible header matching
        findings_match = re.search(
            r"(?:#{1,4}\s+|\*\*)?(?:Key\s+)?Findings?\*?\*?\s*\n(.*?)(?=\n#{1,4}\s+[A-Z]|\n\*\*[A-Z]|---|\Z)",
            raw_report,
            re.DOTALL | re.IGNORECASE,
        )

        if not findings_match:
            return findings

        findings_text = findings_match.group(1)

        # Split by ### Finding headers
        finding_blocks = re.split(r"###\s+Finding\s*\d*:?\s*", findings_text)

        for block in finding_blocks[1:]:  # Skip first empty split
            if not block.strip():
                continue

            # First line is the claim
            lines = block.strip().split("\n")
            claim = lines[0].strip()

            # Extract evidence
            evidence_match = re.search(
                r"\*\*Evidence\*\*:?\s*(.*?)(?=\*\*|\Z)",
                block,
                re.DOTALL | re.IGNORECASE,
            )
            evidence = evidence_match.group(1).strip() if evidence_match else ""

            # Extract confidence
            conf_match = re.search(
                r"\*\*Confidence\*\*:?\s*(High|Medium|Low)", block, re.IGNORECASE
            )
            confidence = (
                ConfidenceLevel(conf_match.group(1).lower())
                if conf_match
                else ConfidenceLevel.MEDIUM
            )

            # Extract implications
            impl_match = re.search(
                r"\*\*Implications\*\*:?\s*(.*?)(?=\*\*|\n\n|\Z)",
                block,
                re.DOTALL | re.IGNORECASE,
            )
            implications = impl_match.group(1).strip() if impl_match else ""

            if claim:
                findings.append(
                    Finding(
                        claim=claim[:500],
                        evidence=evidence[:1000],
                        confidence=confidence,
                        implications=implications[:500],
                    )
                )

        return findings

    async def cross_reference(
        self, other_summaries: List[AgentSummary]
    ) -> List[CrossReference]:
        """
        Round 2: Research connections to other agents' findings.

        Args:
            other_summaries: Summaries from other 3 agents

        Returns:
            List of cross-references found
        """
        # Build prompt from summaries
        summaries_text = "\n\n".join(
            [
                f"**Agent {s.agent_id}: {s.angle_title}**\n"
                + "\n".join(f"- {f}" for f in s.key_findings)
                for s in other_summaries
            ]
        )

        prompt = f"""Review your findings on "{self.angle.title}" in relation to these findings from other researchers:

{summaries_text}

Perform 1-3 additional searches to explore connections, then output your cross-references."""

        return await self.cross_reference_with_prompt(prompt)

    async def cross_reference_with_prompt(self, prompt: str) -> List[CrossReference]:
        """
        Round 2: Research connections using a provided prompt.

        This method is called by Round2Executor with a fully-formatted
        cross-reference prompt.

        Args:
            prompt: The cross-reference prompt from CrossReferencePromptGenerator

        Returns:
            List of cross-references found
        """
        logger.info(
            f"[AGENT-{self.agent_id}] Starting Round 2 cross-reference research"
        )

        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": prompt},
        ]

        # Run limited ReAct loop for cross-referencing
        tools = self.get_available_tools()
        max_iterations = 5  # Allow searches + reasoning

        final_response = ""

        for iteration in range(max_iterations):
            try:
                response = await self.llm_service.get_completion(
                    messages=messages,
                    model=self.config.model,
                    temperature=self.config.temperature,
                    tools=tools,
                    tool_choice="auto",
                    max_tokens=4096,
                )

                if response.get("tool_calls"):
                    # Execute tools
                    tool_calls = response["tool_calls"]
                    tool_results = []

                    for tool_call in tool_calls:
                        args = json.loads(tool_call.function.arguments)
                        result = await self.execute_tool(
                            tool_name=tool_call.function.name,
                            arguments=args,
                        )
                        tool_results.append(
                            {
                                "tool_call_id": tool_call.id,
                                "name": tool_call.function.name,
                                "result": result,
                            }
                        )

                    assistant_message: Dict[str, Any] = {
                        "role": "assistant",
                        "content": response.get("content", ""),
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.function.name,
                                    "arguments": tc.function.arguments,
                                },
                            }
                            for tc in tool_calls
                        ],
                    }
                    messages.append(assistant_message)

                    from app.services.context_launderer import get_context_launderer

                    _xref_cl = get_context_launderer()
                    for tr in tool_results:
                        _xref_laundered = await _xref_cl.process_for_llm(
                            tool_name=tr["name"],
                            raw_result=tr["result"],
                            source_context="deep_research_v2",
                            max_output_chars=10000,
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tr["tool_call_id"],
                                "content": _xref_laundered.content,
                            }
                        )
                else:
                    # No tool calls - agent is done
                    final_response = response.get("content", "")
                    break

            except Exception as e:
                logger.error(f"[AGENT-{self.agent_id}] Cross-ref error: {e}")
                break

        # Parse cross-references from final response
        connections = self._parse_cross_references(final_response)

        logger.info(
            f"[AGENT-{self.agent_id}] Round 2 complete: {len(connections)} connections found"
        )

        return connections

    def _parse_cross_references(self, response: str) -> List[CrossReference]:
        """Parse cross-references from the agent's response."""
        connections = []

        if not response:
            return connections

        # Look for connection sections
        connection_pattern = r"###\s+Connection to (?:Agent\s+)?(\d+|[A-Za-z\s]+)"
        matches = list(re.finditer(connection_pattern, response, re.IGNORECASE))

        for i, match in enumerate(matches):
            # Get the content between this match and the next
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(response)
            content = response[start:end].strip()

            # Try to extract agent ID
            agent_ref = match.group(1)
            try:
                other_agent_id = int(agent_ref)
            except ValueError:
                # Try to infer from context (default to sequential)
                other_agent_id = (i % 3) + 1
                if other_agent_id == self.agent_id:
                    other_agent_id = (other_agent_id % 4) + 1

            # Extract connection type
            type_match = re.search(
                r"\*\*Type\*\*:\s*(supports?|contradicts?|extends?|questions?)",
                content,
                re.IGNORECASE,
            )
            connection_type = type_match.group(1).lower() if type_match else "extends"
            # Normalize to base form
            if connection_type.endswith("s"):
                connection_type = connection_type[:-1]

            # Get description (first paragraph after type)
            description = content
            if type_match:
                description = content[type_match.end() :].strip()
            # Take first paragraph
            description = description.split("\n\n")[0].strip()[:500]

            if description:
                connections.append(
                    CrossReference(
                        other_agent_id=other_agent_id,
                        connection_type=connection_type,
                        description=description,
                    )
                )

        return connections


# =============================================================================
# FACTORY FUNCTION
# =============================================================================


def create_researcher_agent(
    agent_id: int,
    angle: AngleAssignment,
    user_id: str,
    connection_id: Optional[str] = None,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> ResearcherAgent:
    """
    Factory function to create a researcher agent.

    Args:
        agent_id: Agent number (1-4)
        angle: The angle assignment
        user_id: User ID for authorization
        connection_id: Optional Google Cloud connection ID
        emit_event: Optional SSE event callback

    Returns:
        Configured ResearcherAgent instance
    """
    agent_key = f"agent_{agent_id}"
    config = RESEARCHER_CONFIGS.get(agent_key)

    if not config:
        raise ValueError(f"Invalid agent_id: {agent_id}. Must be 1-4.")

    return ResearcherAgent(
        agent_id=agent_id,
        config=config,
        angle=angle,
        user_id=user_id,
        connection_id=connection_id,
        emit_event=emit_event,
    )
