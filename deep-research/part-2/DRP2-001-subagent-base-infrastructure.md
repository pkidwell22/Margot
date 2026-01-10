# DRP2-001: Subagent Base Infrastructure

## Overview

Create the shared infrastructure that all four specialized subagents will inherit from. This includes the base class, tool access layer, output formatting, and configuration management.

## Estimated Time: 2 hours

## Dependencies: None

## Acceptance Criteria

- [ ] Base subagent class with ReAct loop implementation
- [ ] Full tool access layer (all 130+ tools)
- [ ] Shared output schema (Pydantic models)
- [ ] Configuration management for model selection
- [ ] Error handling and timeout management
- [ ] Logging infrastructure for debugging

## Technical Specification

### 1. Configuration (`config.py`)

```python
"""Deep Research Configuration"""
from dataclasses import dataclass
from typing import Optional

@dataclass
class SubagentConfig:
    """Configuration for a research subagent"""
    model: str
    role: str
    focus: str
    max_iterations: int = 8
    max_tool_calls: int = 15
    timeout_seconds: int = 45
    temperature: float = 0.3

# Subagent model assignments
SUBAGENT_CONFIGS = {
    "explorer": SubagentConfig(
        model="zhipu-ai/glm-4.6",
        role="Broad Discovery",
        focus="Cast wide net, find diverse sources, identify key entities",
        max_iterations=8,
        temperature=0.4,  # Slightly higher for creativity
    ),
    "analyst": SubagentConfig(
        model="google/gemini-2.5-flash-preview-05-20",  # With reasoning
        role="Deep Analysis",
        focus="Verify claims, check methodology, assess credibility",
        max_iterations=6,
        temperature=0.2,  # Lower for accuracy
    ),
    "synthesizer": SubagentConfig(
        model="deepseek/deepseek-chat-v3-0324",
        role="Pattern Recognition",
        focus="Find connections, identify themes, spot contradictions",
        max_iterations=6,
        temperature=0.3,
    ),
    "specialist": SubagentConfig(
        model="minimax/minimax-m2",
        role="Domain Expert",
        focus="Technical depth, terminology, expert sources",
        max_iterations=8,
        temperature=0.3,
    ),
}

# Orchestrator config
ORCHESTRATOR_MODEL = "x-ai/grok-4.1-fast"
SYNTHESIS_MODEL = "x-ai/grok-4.1-fast"

# Performance settings
DEEP_RESEARCH_CONFIG = {
    "max_total_time": 120,  # seconds
    "max_sources_per_agent": 15,
    "max_facts_per_agent": 20,
    "parallel_execution": True,
    "citation_accuracy_target": 0.95,
}
```

### 2. Pydantic Models (`models/research.py`)

```python
"""Deep Research Pydantic Models"""
from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field

class SourceType(str, Enum):
    ACADEMIC = "academic"
    NEWS = "news"
    OFFICIAL = "official"
    BLOG = "blog"
    SOCIAL = "social"
    INTERNAL = "internal"  # Drive, Gmail, etc.

class Credibility(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

class EntityType(str, Enum):
    PERSON = "person"
    ORGANIZATION = "org"
    PRODUCT = "product"
    CONCEPT = "concept"
    EVENT = "event"
    LOCATION = "location"

class AgentType(str, Enum):
    EXPLORER = "explorer"
    ANALYST = "analyst"
    SYNTHESIZER = "synthesizer"
    SPECIALIST = "specialist"

class ResearchSource(BaseModel):
    """A source discovered during research"""
    url: str
    title: str
    type: SourceType
    credibility: Credibility
    date: Optional[str] = None
    snippet: Optional[str] = None
    domain: Optional[str] = None

class ResearchFact(BaseModel):
    """A fact extracted from research"""
    claim: str
    confidence: float = Field(ge=0.0, le=1.0)
    sources: list[str]  # URLs
    date: Optional[str] = None
    entities: list[str] = []

class ResearchEntity(BaseModel):
    """An entity discovered during research"""
    name: str
    type: EntityType
    description: str
    mentions: int = 1

class SubagentOutput(BaseModel):
    """Standard output format for all subagents"""
    agent: AgentType
    summary: str
    facts: list[ResearchFact] = []
    sources: list[ResearchSource] = []
    entities: list[ResearchEntity] = []
    gaps: list[str] = []
    contradictions: list[str] = []
    tool_calls_made: int = 0
    execution_time_seconds: float = 0.0

class ResearchState(str, Enum):
    """Research pipeline states"""
    INITIALIZING = "initializing"
    EXPLORING = "exploring"
    ANALYZING = "analyzing"
    SYNTHESIZING = "synthesizing"
    SPECIALIZING = "specializing"
    MERGING = "merging"
    GENERATING_REPORT = "generating_report"
    COMPLETE = "complete"
    ERROR = "error"

class ResearchProgress(BaseModel):
    """Progress update for SSE streaming"""
    state: ResearchState
    progress_percent: int = Field(ge=0, le=100)
    current_agent: Optional[AgentType] = None
    message: str = ""
    sources_found: int = 0
    facts_extracted: int = 0

class ResearchRequest(BaseModel):
    """API request to start research"""
    query: str
    user_id: str
    options: Optional[dict] = None

class ResearchReport(BaseModel):
    """Final research report"""
    id: str
    query: str
    summary: str
    sections: list[dict]  # {title, content, citations}
    sources: list[ResearchSource]
    facts: list[ResearchFact]
    entities: list[ResearchEntity]
    contradictions: list[str]
    gaps: list[str]
    created_at: datetime
    execution_time_seconds: float
```

### 3. Base Subagent Class (`base_subagent.py`)

```python
"""Base class for all research subagents"""
import asyncio
import json
import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Optional

from app.services.llm_service import LLMService
from app.services.deep_research.config import SubagentConfig, SUBAGENT_CONFIGS
from app.models.research import (
    SubagentOutput, AgentType, ResearchFact, 
    ResearchSource, ResearchEntity
)

logger = logging.getLogger(__name__)


class BaseResearchSubagent(ABC):
    """
    Base class for specialized research subagents.
    
    Each subagent implements a ReAct loop with full tool access.
    """
    
    def __init__(
        self,
        agent_type: AgentType,
        user_id: str,
        connection_id: Optional[str] = None,
    ):
        self.agent_type = agent_type
        self.user_id = user_id
        self.connection_id = connection_id
        self.config = SUBAGENT_CONFIGS[agent_type.value]
        self.llm_service = LLMService()
        
        # Tool tracking
        self.tool_calls_made = 0
        self.sources_found: list[ResearchSource] = []
        self.facts_extracted: list[ResearchFact] = []
        self.entities_discovered: list[ResearchEntity] = []
        
    @property
    @abstractmethod
    def system_prompt(self) -> str:
        """Return the agent-specific system prompt"""
        pass
    
    @abstractmethod
    def get_initial_queries(self, research_query: str) -> list[str]:
        """Generate initial search queries based on agent role"""
        pass
    
    def get_available_tools(self) -> list[dict]:
        """
        Return all available tools for this subagent.
        
        Includes: web_search, web_fetch, Google Cloud (68), 
        GitHub (26), Desktop Commander (21), Memory system
        """
        # Import tool definitions from existing infrastructure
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
        
        result = await execute_tool(
            tool_name=tool_name,
            arguments=arguments,
            user_id=self.user_id,
            connection_id=self.connection_id,
        )
        
        return result
    
    async def run(self, research_query: str) -> SubagentOutput:
        """
        Execute the research subagent with ReAct loop.
        
        Returns standardized SubagentOutput.
        """
        start_time = time.time()
        
        logger.info(f"[{self.agent_type.value.upper()}] Starting research: {research_query[:100]}...")
        
        # Build messages
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": self._build_user_prompt(research_query)},
        ]
        
        # ReAct loop
        iteration = 0
        while iteration < self.config.max_iterations:
            iteration += 1
            
            logger.debug(f"[{self.agent_type.value.upper()}] Iteration {iteration}/{self.config.max_iterations}")
            
            # Call LLM with tools
            response = await self.llm_service.get_completion(
                messages=messages,
                model=self.config.model,
                temperature=self.config.temperature,
                tools=self.get_available_tools(),
                tool_choice="auto",
            )
            
            # Check for tool calls
            if response.tool_calls:
                # Execute tools (could parallelize independent ones)
                tool_results = []
                for tool_call in response.tool_calls:
                    try:
                        result = await self.execute_tool(
                            tool_name=tool_call.function.name,
                            arguments=json.loads(tool_call.function.arguments),
                        )
                        tool_results.append({
                            "tool_call_id": tool_call.id,
                            "result": result,
                        })
                        
                        # Process result for sources/facts/entities
                        self._process_tool_result(tool_call.function.name, result)
                        
                    except Exception as e:
                        logger.error(f"Tool error: {tool_call.function.name}: {e}")
                        tool_results.append({
                            "tool_call_id": tool_call.id,
                            "result": {"error": str(e)},
                        })
                
                # Add assistant message and tool results
                messages.append({"role": "assistant", "content": response.content, "tool_calls": response.tool_calls})
                for tr in tool_results:
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tr["tool_call_id"],
                        "content": json.dumps(tr["result"])[:10000],  # Truncate large results
                    })
                    
            else:
                # No tool calls - agent is done
                break
            
            # Check timeout
            if time.time() - start_time > self.config.timeout_seconds:
                logger.warning(f"[{self.agent_type.value.upper()}] Timeout reached")
                break
        
        # Parse final output
        output = self._parse_final_output(response.content)
        output.tool_calls_made = self.tool_calls_made
        output.execution_time_seconds = time.time() - start_time
        
        logger.info(
            f"[{self.agent_type.value.upper()}] Complete: "
            f"{len(output.sources)} sources, {len(output.facts)} facts, "
            f"{output.execution_time_seconds:.1f}s"
        )
        
        return output
    
    def _build_user_prompt(self, research_query: str) -> str:
        """Build the user prompt with query and initial guidance"""
        initial_queries = self.get_initial_queries(research_query)
        
        return f"""
## Research Query
{research_query}

## Suggested Starting Searches
{chr(10).join(f"- {q}" for q in initial_queries)}

## Instructions
Execute your research role. Use tools to gather information, then return your findings in the required JSON format.

When you have gathered sufficient information, respond with ONLY a JSON object (no markdown) in this format:
{{
  "agent": "{self.agent_type.value}",
  "summary": "2-3 sentence overview",
  "facts": [...],
  "sources": [...],
  "entities": [...],
  "gaps": [...],
  "contradictions": [...]
}}
"""
    
    def _process_tool_result(self, tool_name: str, result: Any) -> None:
        """Process tool results to extract sources/facts/entities"""
        # Override in subclasses for specialized extraction
        pass
    
    def _parse_final_output(self, content: str) -> SubagentOutput:
        """Parse the final LLM output into SubagentOutput"""
        try:
            # Try to extract JSON from response
            if "```json" in content:
                json_str = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                json_str = content.split("```")[1].split("```")[0]
            else:
                json_str = content
            
            data = json.loads(json_str.strip())
            return SubagentOutput(
                agent=self.agent_type,
                summary=data.get("summary", ""),
                facts=[ResearchFact(**f) for f in data.get("facts", [])],
                sources=[ResearchSource(**s) for s in data.get("sources", [])],
                entities=[ResearchEntity(**e) for e in data.get("entities", [])],
                gaps=data.get("gaps", []),
                contradictions=data.get("contradictions", []),
            )
        except Exception as e:
            logger.error(f"Failed to parse output: {e}")
            # Return partial results from tool processing
            return SubagentOutput(
                agent=self.agent_type,
                summary=f"Research completed with {len(self.sources_found)} sources found.",
                facts=self.facts_extracted,
                sources=self.sources_found,
                entities=self.entities_discovered,
                gaps=["Output parsing failed - results may be incomplete"],
                contradictions=[],
            )
```

### 4. Tool Router (`tool_router.py`)

```python
"""Route tool calls to appropriate MCP clients"""
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Tool prefix mappings
TOOL_PREFIXES = {
    "web_": "firecrawl",
    "gcloud_": "google_cloud",
    "gmail_": "google_cloud",
    "drive_": "google_cloud",
    "sheets_": "google_cloud",
    "gcal_": "google_cloud",
    "github_": "github",
    "dc_": "desktop_commander",
    "memory_": "memory",
}


async def execute_tool(
    tool_name: str,
    arguments: dict,
    user_id: str,
    connection_id: Optional[str] = None,
) -> Any:
    """
    Execute a tool call by routing to the appropriate service.
    
    Args:
        tool_name: Name of the tool to execute
        arguments: Tool arguments
        user_id: User ID for authorization
        connection_id: Optional Google Cloud connection ID
    
    Returns:
        Tool execution result
    """
    # Determine which client to use
    client_type = None
    for prefix, client in TOOL_PREFIXES.items():
        if tool_name.startswith(prefix):
            client_type = client
            break
    
    if not client_type:
        # Check for non-prefixed tools
        if tool_name in ["web_search", "web_fetch"]:
            client_type = "firecrawl"
        else:
            raise ValueError(f"Unknown tool: {tool_name}")
    
    # Route to appropriate client
    if client_type == "firecrawl":
        from app.services.search_service import SearchService
        search = SearchService()
        if tool_name == "web_search":
            return await search.search_web(**arguments)
        elif tool_name == "web_fetch":
            return await search.fetch_page(**arguments)
    
    elif client_type == "google_cloud":
        from app.mcp.google_cloud_client import GoogleCloudMCPClient
        client = GoogleCloudMCPClient()
        return await client.execute_tool(
            tool_name=tool_name,
            arguments=arguments,
            user_id=user_id,
            connection_id=connection_id,
        )
    
    elif client_type == "github":
        from app.mcp.github_client import GitHubMCPClient
        client = GitHubMCPClient()
        return await client.execute_tool(tool_name, arguments)
    
    elif client_type == "desktop_commander":
        from app.mcp.desktop_commander_client import DesktopCommanderClient
        client = DesktopCommanderClient()
        return await client.execute_tool(tool_name, arguments)
    
    elif client_type == "memory":
        from app.services.memory.manager import MemoryManager
        manager = MemoryManager(user_id=user_id)
        # Route to appropriate memory method
        if tool_name == "memory_search_semantic":
            return await manager.semantic.retrieve(**arguments)
        elif tool_name == "memory_search_episodic":
            return await manager.episodic.retrieve(**arguments)
        # Add more memory tools as needed
    
    raise ValueError(f"Unhandled tool: {tool_name}")
```

### 5. Tool Definitions Aggregator (`tool_definitions.py`)

```python
"""Aggregate all tool definitions for subagents"""
from typing import Optional


def get_all_tool_definitions(
    include_web: bool = True,
    include_google_cloud: bool = True,
    include_github: bool = True,
    include_desktop_commander: bool = True,
    include_memory: bool = True,
) -> list[dict]:
    """
    Get all tool definitions for research subagents.
    
    Returns OpenAI-compatible tool definitions.
    """
    tools = []
    
    if include_web:
        tools.extend(get_web_tools())
    
    if include_google_cloud:
        tools.extend(get_google_cloud_tools())
    
    if include_github:
        tools.extend(get_github_tools())
    
    if include_desktop_commander:
        tools.extend(get_desktop_commander_tools())
    
    if include_memory:
        tools.extend(get_memory_tools())
    
    return tools


def get_web_tools() -> list[dict]:
    """Web search and fetch tools"""
    return [
        {
            "type": "function",
            "function": {
                "name": "web_search",
                "description": "Search the web for information. Returns top 10 results with titles, URLs, and snippets.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query"
                        },
                        "num_results": {
                            "type": "integer",
                            "description": "Number of results (default 10, max 20)",
                            "default": 10
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "web_fetch",
                "description": "Fetch the full content of a web page. Use after web_search to get full article text.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "url": {
                            "type": "string",
                            "description": "URL to fetch"
                        }
                    },
                    "required": ["url"]
                }
            }
        }
    ]


def get_google_cloud_tools() -> list[dict]:
    """Import Google Cloud tool definitions from MCP server"""
    from app.mcp.google_cloud_mcp_server import TOOL_DEFINITIONS
    return TOOL_DEFINITIONS


def get_github_tools() -> list[dict]:
    """Import GitHub tool definitions"""
    from app.mcp.github_mcp_server import TOOL_DEFINITIONS
    return TOOL_DEFINITIONS


def get_desktop_commander_tools() -> list[dict]:
    """Import Desktop Commander tool definitions"""
    from app.mcp.desktop_commander_server import TOOL_DEFINITIONS
    return TOOL_DEFINITIONS


def get_memory_tools() -> list[dict]:
    """Memory system tools"""
    return [
        {
            "type": "function",
            "function": {
                "name": "memory_search_semantic",
                "description": "Search user's semantic memory for relevant facts and preferences",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "top_k": {"type": "integer", "default": 5}
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "memory_search_episodic",
                "description": "Search user's episodic memory for past conversations and research",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "top_k": {"type": "integer", "default": 5},
                        "days_ago": {"type": "integer", "description": "Only search within N days"}
                    },
                    "required": ["query"]
                }
            }
        }
    ]
```

## Files to Create

1. `app/services/deep_research/__init__.py`
2. `app/services/deep_research/config.py`
3. `app/services/deep_research/base_subagent.py`
4. `app/mcp/tool_router.py`
5. `app/mcp/tool_definitions.py`
6. `app/models/research.py`

## Testing

```python
# Test base subagent instantiation
from app.services.deep_research.base_subagent import BaseResearchSubagent
from app.models.research import AgentType

# Verify tool definitions load
from app.mcp.tool_definitions import get_all_tool_definitions
tools = get_all_tool_definitions()
assert len(tools) >= 100, f"Expected 100+ tools, got {len(tools)}"

# Verify tool routing
from app.mcp.tool_router import execute_tool
result = await execute_tool("web_search", {"query": "test"}, "user-123")
assert "results" in result
```

## Notes

- Tool definitions must be imported from existing MCP servers
- Each subagent inherits full tool access but may use different subsets
- Tool routing handles authorization and connection management
- Output format is standardized for easy merging in synthesis phase
