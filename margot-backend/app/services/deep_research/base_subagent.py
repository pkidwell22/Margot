"""
Base Research Subagent - Part 2 Architecture

Abstract base class for specialized research subagents (Explorer, Analyst,
Synthesizer, Specialist). Implements ReAct loop with full tool access.
"""

import asyncio
import json
import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Optional, List, Callable, Awaitable
from urllib.parse import urlparse

from app.services.llm_service import get_llm_service
from app.services.deep_research.config import (
    SUBAGENT_CONFIGS,
    get_system_prompt,
)
from app.models.research import (
    SubagentOutput,
    SpecializedAgentType,
    SpecializedFact,
    SpecializedSource,
    SpecializedEntity,
    SourceType,
    SourceCredibility,
    EntityType,
)

logger = logging.getLogger(__name__)


class BaseResearchSubagent(ABC):
    """
    Abstract base class for specialized research subagents.

    Each subagent implements a ReAct (Reason + Act) loop with full tool access.
    Subclasses must implement:
    - get_initial_queries(): Generate starting queries for this agent's role
    - _process_tool_result(): Extract sources/facts/entities from tool results
    """

    def __init__(
        self,
        agent_type: SpecializedAgentType,
        user_id: str,
        connection_id: Optional[str] = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ):
        """
        Initialize a specialized research subagent.

        Args:
            agent_type: Type of agent (explorer, analyst, synthesizer, specialist)
            user_id: User ID for authorization
            connection_id: Optional Google Cloud connection ID
            emit_event: Optional callback to emit SSE events
        """
        self.agent_type = agent_type
        self.user_id = user_id
        self.connection_id = connection_id
        self.emit_event = emit_event

        # Get configuration for this agent type
        self.config = SUBAGENT_CONFIGS[agent_type.value]
        self.system_prompt = get_system_prompt(agent_type.value)

        # LLM service
        self.llm_service = get_llm_service()

        # Tracking
        self.tool_calls_made = 0
        self.sources_found: List[SpecializedSource] = []
        self.facts_extracted: List[SpecializedFact] = []
        self.entities_discovered: List[SpecializedEntity] = []
        self.gaps: List[str] = []
        self.contradictions: List[str] = []

    @abstractmethod
    def get_initial_queries(self, research_query: str) -> List[str]:
        """
        Generate initial search queries based on agent role.

        Args:
            research_query: The user's research query

        Returns:
            List of 2-4 search queries to start with
        """
        pass

    def get_available_tools(self) -> List[dict]:
        """
        Return all available tools for this subagent.

        Includes: web_search, web_fetch, Google Cloud, GitHub,
        Desktop Commander, Memory system
        """
        from app.mcp.tool_definitions import get_all_tool_definitions

        return get_all_tool_definitions(
            include_web=True,
            include_google_cloud=True,
            include_github=True,
            include_desktop_commander=True,
            include_memory=True,
        )

    async def execute_tool(self, tool_name: str, arguments: dict) -> Any:
        """
        Execute a tool call and return results.

        Routes to appropriate MCP client based on tool prefix.
        """
        from app.mcp.tool_router import execute_tool

        self.tool_calls_made += 1

        try:
            result = await execute_tool(
                tool_name=tool_name,
                arguments=arguments,
                user_id=self.user_id,
                connection_id=self.connection_id,
            )

            # Process result for sources/facts/entities
            await self._process_tool_result(tool_name, arguments, result)

            return result

        except Exception as e:
            logger.error(f"[{self.agent_type.value.upper()}] Tool error {tool_name}: {e}")
            return {"error": str(e)}

    async def run(self, research_query: str) -> SubagentOutput:
        """
        Execute the research subagent with ReAct loop.

        Args:
            research_query: The research topic/question

        Returns:
            SubagentOutput with findings, sources, entities, etc.
        """
        start_time = time.time()

        logger.info(
            f"[{self.agent_type.value.upper()}] Starting research: "
            f"{research_query[:80]}..."
        )

        # Emit start event
        if self.emit_event:
            await self.emit_event({
                "type": "subagent_started",
                "agent": self.agent_type.value,
                "role": self.config.role,
            })

        # Build initial messages
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": self._build_user_prompt(research_query)},
        ]

        # Get tools
        tools = self.get_available_tools()

        # ReAct loop
        iteration = 0
        while iteration < self.config.max_iterations:
            iteration += 1

            logger.debug(
                f"[{self.agent_type.value.upper()}] Iteration "
                f"{iteration}/{self.config.max_iterations}"
            )

            # Check timeout
            elapsed = time.time() - start_time
            if elapsed > self.config.timeout_seconds:
                logger.warning(
                    f"[{self.agent_type.value.upper()}] Timeout reached "
                    f"({elapsed:.1f}s)"
                )
                break

            # Check tool call limit
            if self.tool_calls_made >= self.config.max_tool_calls:
                logger.info(
                    f"[{self.agent_type.value.upper()}] Tool call limit reached "
                    f"({self.tool_calls_made})"
                )
                break

            try:
                # Call LLM with tools
                response = await self.llm_service.get_completion(
                    messages=messages,
                    model=self.config.model,
                    temperature=self.config.temperature,
                    tools=tools,
                    tool_choice="auto",
                    max_tokens=4096,
                )

                # Check for tool calls
                if response.get("tool_calls"):
                    tool_calls = response["tool_calls"]

                    # Execute tools (could parallelize independent ones)
                    tool_results = []
                    for tool_call in tool_calls:
                        try:
                            args = json.loads(tool_call.function.arguments)
                            result = await self.execute_tool(
                                tool_name=tool_call.function.name,
                                arguments=args,
                            )
                            tool_results.append({
                                "tool_call_id": tool_call.id,
                                "name": tool_call.function.name,
                                "result": result,
                            })

                        except Exception as e:
                            logger.error(
                                f"Tool execution error: "
                                f"{tool_call.function.name}: {e}"
                            )
                            tool_results.append({
                                "tool_call_id": tool_call.id,
                                "name": tool_call.function.name,
                                "result": {"error": str(e)},
                            })

                    # Add assistant message with tool calls
                    messages.append({
                        "role": "assistant",
                        "content": response.get("content", ""),
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.function.name,
                                    "arguments": tc.function.arguments,
                                }
                            }
                            for tc in tool_calls
                        ],
                    })

                    # Add tool results (processed through context launderer)
                    from app.services.context_launderer import get_context_launderer

                    _dr_cl = get_context_launderer()
                    for tr in tool_results:
                        _dr_laundered = await _dr_cl.process_for_llm(
                            tool_name=tr["name"] if "name" in tr else "unknown",
                            raw_result=tr["result"],
                            source_context="deep_research",
                        )
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tr["tool_call_id"],
                            "content": _dr_laundered.content,
                        })

                    # Emit progress
                    if self.emit_event:
                        await self.emit_event({
                            "type": "subagent_progress",
                            "agent": self.agent_type.value,
                            "iteration": iteration,
                            "tool_calls": self.tool_calls_made,
                            "sources": len(self.sources_found),
                            "facts": len(self.facts_extracted),
                        })

                else:
                    # No tool calls - agent is done
                    logger.info(
                        f"[{self.agent_type.value.upper()}] Agent finished "
                        f"(no tool calls)"
                    )
                    break

            except Exception as e:
                logger.error(
                    f"[{self.agent_type.value.upper()}] LLM error: {e}"
                )
                self.gaps.append(f"LLM error during research: {str(e)}")
                break

        # Get final output from LLM
        output = await self._get_final_output(messages, research_query)

        # Set execution time
        output.execution_time_seconds = time.time() - start_time
        output.tool_calls_made = self.tool_calls_made

        # Emit completion
        if self.emit_event:
            await self.emit_event({
                "type": "subagent_complete",
                "agent": self.agent_type.value,
                "sources": len(output.sources),
                "facts": len(output.facts),
                "time": output.execution_time_seconds,
            })

        logger.info(
            f"[{self.agent_type.value.upper()}] Complete: "
            f"{len(output.sources)} sources, {len(output.facts)} facts, "
            f"{output.execution_time_seconds:.1f}s"
        )

        return output

    def _build_user_prompt(self, research_query: str) -> str:
        """Build the user prompt with query and initial guidance"""
        initial_queries = self.get_initial_queries(research_query)

        return f"""## Research Query
{research_query}

## Your Role: {self.config.role}
{self.config.focus}

## Suggested Starting Searches
{chr(10).join(f"- {q}" for q in initial_queries)}

## Instructions
1. Use the available tools to gather information
2. Execute searches and fetch relevant content
3. When you have gathered sufficient information, stop calling tools
4. Your final message should be ONLY a JSON object with your findings

## Required Output Format
When done, respond with ONLY a JSON object (no markdown code blocks):
{{
  "agent": "{self.agent_type.value}",
  "summary": "2-3 sentence overview of your findings",
  "facts": [
    {{
      "claim": "Specific factual claim",
      "confidence": 0.85,
      "sources": ["url1", "url2"],
      "date": "2025-01-15",
      "entities": ["Entity1", "Entity2"]
    }}
  ],
  "sources": [
    {{
      "url": "https://...",
      "title": "Source Title",
      "type": "web|academic|news|official|blog",
      "credibility": "high|medium|low",
      "date": "2025-01-15",
      "snippet": "Brief excerpt"
    }}
  ],
  "entities": [
    {{
      "name": "Entity Name",
      "type": "person|org|product|concept|technology",
      "description": "Brief description"
    }}
  ],
  "gaps": ["What you couldn't find"],
  "contradictions": ["Conflicting information noticed"]
}}
"""

    async def _process_tool_result(
        self,
        tool_name: str,
        arguments: dict,
        result: Any
    ) -> None:
        """
        Process tool results to extract sources/facts/entities.

        Override in subclasses for specialized extraction.
        """
        # Handle web search results
        if tool_name == "web_search" and isinstance(result, dict):
            if result.get("success") and result.get("data"):
                for item in result["data"][:10]:
                    source = SpecializedSource(
                        url=item.get("url", ""),
                        title=item.get("title", "Untitled"),
                        type=SourceType.WEB,
                        credibility=self._assess_credibility(item.get("url", "")),
                        snippet=item.get("description", item.get("snippet", "")),
                        domain=self._extract_domain(item.get("url", "")),
                    )
                    # Avoid duplicates
                    if not any(s.url == source.url for s in self.sources_found):
                        self.sources_found.append(source)

    async def _get_final_output(
        self,
        messages: List[dict],
        research_query: str
    ) -> SubagentOutput:
        """Get the final structured output from the agent"""
        try:
            # Ask for final output
            messages.append({
                "role": "user",
                "content": (
                    "Please provide your final findings as a JSON object now. "
                    "Include all sources you found, facts extracted, entities "
                    "discovered, and any gaps or contradictions. "
                    "Respond with ONLY the JSON, no markdown."
                ),
            })

            response = await self.llm_service.get_completion(
                messages=messages,
                model=self.config.model,
                temperature=0.2,  # Lower for structured output
                max_tokens=4096,
            )

            content = response.get("content", "")
            return self._parse_json_output(content)

        except Exception as e:
            logger.error(f"Failed to get final output: {e}")
            # Return what we collected during tool processing
            return SubagentOutput(
                agent=self.agent_type,
                summary=f"Research completed with {len(self.sources_found)} sources.",
                facts=self.facts_extracted,
                sources=self.sources_found,
                entities=self.entities_discovered,
                gaps=self.gaps + ["Final output parsing failed"],
                contradictions=self.contradictions,
            )

    def _parse_json_output(self, content: str) -> SubagentOutput:
        """Parse JSON output from the agent"""
        try:
            # Try to extract JSON from response
            json_str = content.strip()

            # Remove markdown code blocks if present
            if "```json" in json_str:
                json_str = json_str.split("```json")[1].split("```")[0]
            elif "```" in json_str:
                json_str = json_str.split("```")[1].split("```")[0]

            data = json.loads(json_str.strip())

            # Parse facts
            facts = []
            for f in data.get("facts", []):
                try:
                    facts.append(SpecializedFact(
                        claim=f.get("claim", ""),
                        confidence=float(f.get("confidence", 0.5)),
                        sources=f.get("sources", []),
                        date=f.get("date"),
                        entities=f.get("entities", []),
                    ))
                except Exception:
                    continue

            # Parse sources
            sources = []
            for s in data.get("sources", []):
                try:
                    sources.append(SpecializedSource(
                        url=s.get("url", ""),
                        title=s.get("title", ""),
                        type=self._parse_source_type(s.get("type", "web")),
                        credibility=self._parse_credibility(s.get("credibility", "medium")),
                        date=s.get("date"),
                        snippet=s.get("snippet"),
                        domain=s.get("domain") or self._extract_domain(s.get("url", "")),
                    ))
                except Exception:
                    continue

            # Parse entities
            entities = []
            for e in data.get("entities", []):
                try:
                    entities.append(SpecializedEntity(
                        name=e.get("name", ""),
                        type=self._parse_entity_type(e.get("type", "concept")),
                        description=e.get("description", ""),
                    ))
                except Exception:
                    continue

            # Merge with what we collected during tool processing
            all_sources = self._merge_sources(sources, self.sources_found)
            all_facts = facts + self.facts_extracted
            all_entities = entities + self.entities_discovered

            return SubagentOutput(
                agent=self.agent_type,
                summary=data.get("summary", ""),
                facts=all_facts,
                sources=all_sources,
                entities=all_entities,
                gaps=data.get("gaps", []) + self.gaps,
                contradictions=data.get("contradictions", []) + self.contradictions,
            )

        except json.JSONDecodeError as e:
            logger.error(f"JSON parse error: {e}")
            # Return what we collected
            return SubagentOutput(
                agent=self.agent_type,
                summary=f"Research completed with {len(self.sources_found)} sources.",
                facts=self.facts_extracted,
                sources=self.sources_found,
                entities=self.entities_discovered,
                gaps=self.gaps + ["JSON parsing failed - using collected data"],
                contradictions=self.contradictions,
            )

    def _merge_sources(
        self,
        parsed: List[SpecializedSource],
        collected: List[SpecializedSource]
    ) -> List[SpecializedSource]:
        """Merge sources, removing duplicates by URL"""
        seen_urls = set()
        merged = []

        for source in parsed + collected:
            if source.url and source.url not in seen_urls:
                seen_urls.add(source.url)
                merged.append(source)

        return merged

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL"""
        try:
            parsed = urlparse(url)
            domain = parsed.netloc
            if domain.startswith("www."):
                domain = domain[4:]
            return domain
        except Exception:
            return ""

    def _assess_credibility(self, url: str) -> SourceCredibility:
        """Assess source credibility based on domain"""
        domain = self._extract_domain(url).lower()

        high_credibility = [
            ".gov", ".edu", "nature.com", "science.org", "arxiv.org",
            "ieee.org", "acm.org", "nih.gov", "who.int", "un.org",
            "reuters.com", "apnews.com", "bbc.com", "nytimes.com",
        ]

        low_credibility = [
            "reddit.com", "quora.com", "facebook.com", "twitter.com",
            "tiktok.com", "instagram.com",
        ]

        for hc in high_credibility:
            if hc in domain:
                return SourceCredibility.HIGH

        for lc in low_credibility:
            if lc in domain:
                return SourceCredibility.LOW

        return SourceCredibility.MEDIUM

    def _parse_source_type(self, type_str: str) -> SourceType:
        """Parse source type string to enum"""
        type_map = {
            "web": SourceType.WEB,
            "academic": SourceType.ACADEMIC,
            "news": SourceType.WEB,
            "official": SourceType.WEB,
            "blog": SourceType.WEB,
            "github": SourceType.GITHUB,
            "google_drive": SourceType.GOOGLE_DRIVE,
            "gmail": SourceType.GMAIL,
            "memory": SourceType.MEMORY,
        }
        return type_map.get(type_str.lower(), SourceType.WEB)

    def _parse_credibility(self, cred_str: str) -> SourceCredibility:
        """Parse credibility string to enum"""
        cred_map = {
            "high": SourceCredibility.HIGH,
            "medium": SourceCredibility.MEDIUM,
            "low": SourceCredibility.LOW,
        }
        return cred_map.get(cred_str.lower(), SourceCredibility.MEDIUM)

    def _parse_entity_type(self, type_str: str) -> EntityType:
        """Parse entity type string to enum"""
        type_map = {
            "person": EntityType.PERSON,
            "org": EntityType.ORGANIZATION,
            "organization": EntityType.ORGANIZATION,
            "company": EntityType.ORGANIZATION,
            "product": EntityType.PRODUCT,
            "concept": EntityType.CONCEPT,
            "event": EntityType.EVENT,
            "location": EntityType.LOCATION,
            "technology": EntityType.TECHNOLOGY,
            "tech": EntityType.TECHNOLOGY,
        }
        return type_map.get(type_str.lower(), EntityType.CONCEPT)
