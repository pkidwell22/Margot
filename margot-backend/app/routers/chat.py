"""Chat completion endpoints with tool calling support."""
from fastapi import APIRouter, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from app.services.llm_service import LLMService
from app.services.firecrawl_service import FirecrawlService
from app.mcp.desktop_commander_client import get_desktop_commander_client
import json
import logging
import os
import time
from pathlib import Path

logger = logging.getLogger(__name__)

# Global cache for tool schemas (loaded once at startup)
_TOOLS_CACHE: Optional[List[Dict[str, Any]]] = None
_TOOLS_CACHE_LOADED = False

# Load system prompt from external file
PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"  # Go up to margot-backend/
COORDINATOR_PROMPT_FILE = PROMPTS_DIR / "coordinator.txt"

def load_system_prompt(prompt_file: Path) -> str:
    """Load system prompt from file with error handling."""
    try:
        with open(prompt_file, "r", encoding="utf-8") as f:
            prompt = f.read().strip()
        logger.info(f"Loaded system prompt from {prompt_file.name} ({len(prompt)} chars)")
        return prompt
    except FileNotFoundError:
        logger.error(f"System prompt file not found: {prompt_file}")
        # Fallback to minimal prompt
        return "You are Margot, an intelligent AI assistant with web search capabilities."
    except Exception as e:
        logger.error(f"Error loading system prompt: {e}")
        return "You are Margot, an intelligent AI assistant with web search capabilities."

# Load prompt once at startup
SYSTEM_PROMPT = load_system_prompt(COORDINATOR_PROMPT_FILE)
logger.info(f"System prompt ready: {len(SYSTEM_PROMPT)} characters")

router = APIRouter(prefix="/chat", tags=["chat"])
llm_service = LLMService()
search_service = FirecrawlService()

# ReAct loop configuration
MAX_TOOL_ITERATIONS = 7  # Pattern: N tool calls + 1 text response
                         # Simple: 1 tool + response = 2 iterations
                         # Medium: 3 tools + response = 4 iterations
                         # Complex: 5 tools + response = 6 iterations
                         # Prevents infinite loops while allowing complex workflows


# Define search tool for function calling
SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "search_web",
        "description": "Search the web for ANY information after April 2024. Returns 10 comprehensive results by default. REQUIRED for: election results (2024+), sports outcomes (2024+), current prices/stocks, recent news, product releases, anything with '2024'/'2025'/'latest'/'recent' in the query. DO NOT guess - search!",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query. Be specific and include relevant keywords."
                },
                "num_results": {
                    "type": "integer",
                    "description": "Number of results to return (1-20). Default is 10 for comprehensive coverage.",
                    "default": 10
                }
            },
            "required": ["query"]
        }
    }
}


async def get_all_available_tools() -> List[Dict[str, Any]]:
    """Get all available tools from Firecrawl, Desktop Commander, and GitHub"""
    tools = []

    # Add Firecrawl search tool
    tools.append(SEARCH_TOOL)

    # Add Desktop Commander tools
    try:
        dc_client = await get_desktop_commander_client()
        dc_tools = dc_client.get_tools_for_llm()
        tools.extend(dc_tools)
        logger.info(f"Loaded {len(dc_tools)} Desktop Commander tools")
    except Exception as e:
        logger.warning(f"Could not load Desktop Commander tools: {e}")

    # Add GitHub tools
    try:
        from app.mcp.github_client import get_github_client
        github_client = await get_github_client()
        github_tools = github_client.get_tools_for_llm()
        tools.extend(github_tools)
        logger.info(f"Loaded {len(github_tools)} GitHub tools")
    except Exception as e:
        logger.warning(f"Could not load GitHub tools: {e}")

    return tools


async def initialize_tools_cache():
    """
    Load all tool schemas ONCE at startup and cache them.
    This prevents loading tools on every request (5-10s delay).
    """
    global _TOOLS_CACHE, _TOOLS_CACHE_LOADED

    if _TOOLS_CACHE_LOADED:
        return _TOOLS_CACHE

    print("[CACHE] Initializing tool schemas cache...")
    logger.info("[CACHE] Initializing tool schemas cache...")
    start_time = time.time()

    tools = []

    # Always load web search
    tools.append(SEARCH_TOOL)
    logger.info(f"   - Loaded: 1 web search tool")

    # Always load Desktop Commander tools
    try:
        dc_client = await get_desktop_commander_client()
        all_dc_tools = dc_client.get_tools_for_llm()

        # Filter out debug tools
        DC_DEBUG_TOOLS = [
            "get_recent_tool_calls",
            "get_usage_stats",
            "give_feedback_to_desktop_commander",
            "get_prompts",
        ]

        dc_tools = [
            tool for tool in all_dc_tools
            if tool["function"]["name"] not in DC_DEBUG_TOOLS
        ]

        tools.extend(dc_tools)
        logger.info(f"   - Loaded: {len(dc_tools)}/{len(all_dc_tools)} Desktop Commander tools (excluded {len(DC_DEBUG_TOOLS)} debug tools)")
    except Exception as e:
        logger.warning(f"Could not load Desktop Commander tools: {e}")

    # Always load GitHub tools
    try:
        from app.mcp.github_client import get_github_client
        github_client = await get_github_client()
        github_tools = github_client.get_tools_for_llm()
        tools.extend(github_tools)
        logger.info(f"   - Loaded: {len(github_tools)} GitHub tools")
    except Exception as e:
        logger.warning(f"Could not load GitHub tools: {e}")

    # Always load Google Cloud tools (if authenticated)
    try:
        from app.mcp.google_cloud_client import get_google_cloud_client
        gcloud_client = await get_google_cloud_client()
        all_gcloud_tools = gcloud_client.get_tools_for_llm()

        # BANNED TOOLS - Filter these out to prevent issues
        BANNED_TOOLS = [
            # Validation tools that cause loops
            "gcloud_find_ga4_property",
            "gcloud_list_ga4_properties",
            "gcloud_get_account_summaries",
            # Confusing/redundant tools
            "gcloud_run_report",  # Use gcloud_run_ga4_report instead (simpler)
            "gcloud_run_realtime_report",  # Rarely needed, confusing
            # Debug tools that waste calls
            "get_recent_tool_calls",  # Debug only, not for normal queries
            "get_usage_stats",  # Debug only
        ]

        # Filter out banned tools
        filtered_tools = []
        for tool in all_gcloud_tools:
            tool_name = tool["function"]["name"]
            if tool_name not in BANNED_TOOLS:
                filtered_tools.append(tool)

        tools.extend(filtered_tools)
        logger.info(f"   - Loaded: {len(filtered_tools)}/{len(all_gcloud_tools)} Google Cloud tools (banned {len(BANNED_TOOLS)} tools)")

    except RuntimeError as e:
        logger.warning(f"Google Cloud not authenticated: {e}")
    except Exception as e:
        logger.warning(f"Could not load Google Cloud tools: {e}")

    _TOOLS_CACHE = tools
    _TOOLS_CACHE_LOADED = True

    elapsed = time.time() - start_time
    msg = f"[OK] Tool cache initialized: {len(tools)} tools in {elapsed:.2f}s"
    print(msg)
    logger.info(msg)

    return tools


async def get_tools_for_query(
    query: str,
    conversation_history: List[Dict[str, str]]
) -> tuple[List[Dict], Optional[str]]:
    """
    Get cached tool schemas (loaded once at startup).

    Args:
        query: Current user query
        conversation_history: Previous messages

    Returns:
        (tools_list, tool_choice_param)
    """
    # Use cached tools (instant!)
    tools = _TOOLS_CACHE if _TOOLS_CACHE is not None else []

    if not tools:
        logger.warning("[CACHE] Tools cache not initialized, loading now...")
        tools = await initialize_tools_cache()

    # Determine tool_choice based on query intent
    query_lower = query.lower()
    
    # Force tool usage for queries that MUST use actual data
    force_tool_keywords = [
        # GA4/Analytics queries
        'revenue', 'transactions', 'purchases', 'sales', 'orders',
        'conversions', 'sessions', 'users', 'pageviews', 'analytics',
        'gate depot', 'light exports',  # Our property names
        # GSC queries  
        'search console', 'search queries', 'impressions', 'clicks',
        'search performance', 'top queries',
        # GMC queries
        'merchant', 'products', 'product feed',
        # General data queries
        'how many', 'how much', 'total', 'count',
    ]
    
    needs_forced_tool = any(keyword in query_lower for keyword in force_tool_keywords)
    
    if needs_forced_tool and tools:
        tool_choice = "required"
        logger.info(f"[FORCE] Forcing tool usage for data query")
    else:
        tool_choice = "auto" if tools else None

    logger.info(f"[TOTAL] Loaded {len(tools)} tools total | tool_choice: {tool_choice}")
    return tools, tool_choice


class Message(BaseModel):
    """Chat message model."""
    role: str
    content: str


class ChatRequest(BaseModel):
    """Chat completion request."""
    messages: list[Message]
    model: Optional[str] = None
    temperature: float = 0.3  # Lower for deterministic tool calling
    max_tokens: int = 4096
    stream: bool = True


def should_force_search(query: str, context: Optional[dict] = None) -> tuple[bool, str]:
    """
    Enhanced pattern detection with confidence scoring.
    Returns: (should_force: bool, reason: str)
    """
    query_lower = query.lower()

    # Category 1: Temporal indicators (HIGH confidence)
    temporal_patterns = {
        'explicit_dates': ['2024', '2025', '2026'],
        'recent': ['latest', 'recent', 'current', 'now', 'today', 'yesterday', 'this week', 'this month', 'this year'],
        'future': ['upcoming', 'next', 'will be', 'going to'],
    }

    # Category 2: Event indicators (HIGH confidence)
    event_patterns = {
        'results': ['who won', 'winner', 'result', 'score', 'outcome'],
        'elections': ['election', 'vote', 'ballot', 'elected', 'won the'],
        'sports': ['game', 'match', 'championship', 'playoffs', 'season'],
        'news': ['news', 'announcement', 'breaking', 'update', 'report'],
    }

    # Category 3: Market/Real-time data (HIGH confidence)
    market_patterns = {
        'prices': ['price', 'cost', 'worth', 'value', 'trading at'],
        'stocks': ['stock', 'share', 'market', 'ticker', 'nasdaq', 'dow'],
        'crypto': ['bitcoin', 'crypto', 'ethereum', 'btc', 'eth'],
        'rates': ['interest rate', 'exchange rate', 'mortgage rate'],
    }

    # Category 4: Comparative queries (MEDIUM confidence)
    comparative_patterns = ['vs', 'versus', 'compared to', 'difference between', 'better than']

    # Category 5: Verification queries (MEDIUM confidence)
    verification_patterns = ['did', 'has', 'have', 'is it true', 'verify', 'confirm', 'check']

    # Category 6: EXPLICIT SEARCH REQUESTS (HIGHEST confidence - user literally asking to search!)
    explicit_search_patterns = [
        'search for',
        'search the web',
        'search online',
        'look up',
        'look that up',
        'find out',
        'can you search',
        'please search',
        'you can search',
        'go ahead and search',
        'do a search'
    ]

    # Check explicit search requests FIRST (highest priority)
    for pattern in explicit_search_patterns:
        if pattern in query_lower:
            return True, f"EXPLICIT search request: '{pattern}'"

    # Check each category
    for category, patterns in temporal_patterns.items():
        for pattern in patterns:
            if pattern in query_lower:
                return True, f"Temporal indicator: '{pattern}' ({category})"

    for category, patterns in event_patterns.items():
        for pattern in patterns:
            if pattern in query_lower:
                return True, f"Event indicator: '{pattern}' ({category})"

    for category, patterns in market_patterns.items():
        for pattern in patterns:
            if pattern in query_lower:
                return True, f"Market indicator: '{pattern}' ({category})"

    # Comparative queries + any temporal word = force search
    if any(p in query_lower for p in comparative_patterns):
        if any(p in query_lower for p in temporal_patterns['recent']):
            return True, "Comparative + temporal indicator"

    # Verification queries about recent events = force search
    if any(p in query_lower for p in verification_patterns):
        if any(p in query_lower for p in event_patterns['elections'] + event_patterns['sports']):
            return True, "Verification query about events"

    # Category 7: File operation patterns (HIGH confidence - for Desktop Commander)
    
    # Check for file paths FIRST (highest priority)
    import re
    file_path_patterns = [
        r'/[Uu]sers/\w+',  # Mac/Linux home paths
        r'~/[\w/]+',        # Home directory shorthand
        r'C:\\',            # Windows paths
        r'D:\\',            # Windows paths
        r'/[\w/]+\.[\w]+',  # Any path with file extension
    ]
    
    for pattern in file_path_patterns:
        if re.search(pattern, query):  # Use original query, not lowercased
            return True, f"File path detected: matches {pattern}"
    
    file_patterns = {
        'file_ops': ['file', 'folder', 'directory', 'read', 'write', 'list'],
        'locations': ['my desktop', 'my documents', 'my downloads', 'my home', 'my code', 'my project', 'my backend', 'my frontend'],
        'code_review': ['look at', 'check', 'examine', 'review', 'analyze', 'tell me what you think'],
        'data_analysis': ['analyze csv', 'analyze data', 'analyze file', 'parse'],
        'terminal': ['run', 'execute', 'command', 'terminal', 'process'],
        'search': ['find files', 'search files', 'search for', 'locate file']
    }

    for category, patterns in file_patterns.items():
        for pattern in patterns:
            if pattern in query_lower:
                return True, f"File operation: '{pattern}' ({category})"

    return False, "No tool patterns detected"


def analyze_context(messages: list[dict], current_query: str) -> dict:
    """
    Analyze recent conversation for context clues.
    Returns indicators that might influence search decision.
    """
    context = {
        'previous_was_search': False,
        'discussing_current_events': False,
        'follow_up_question': False,
    }

    if not messages or len(messages) < 1:
        return context

    # Check if previous message (last in history) was a search result
    prev_message = messages[-1] if messages else None

    if prev_message and prev_message.get('role') == 'assistant':
        content = prev_message.get('content', '') if prev_message.get('content') else ''

        # Was previous response from search?
        if 'Search results for' in content or "I'll look that up" in content:
            context['previous_was_search'] = True

        # Is conversation about current events?
        if any(word in content.lower() for word in ['2024', '2025', 'recent', 'latest', 'election', 'news']):
            context['discussing_current_events'] = True

    # Check if current query is a follow-up
    current_query_lower = current_query.lower()
    follow_up_indicators = ['what about', 'how about', 'and', 'also', 'too', 'what were', 'who else']

    if any(indicator in current_query_lower for indicator in follow_up_indicators):
        context['follow_up_question'] = True

    return context


def calculate_search_confidence(query: str, context: dict) -> float:
    """
    Calculate 0-1 confidence that search is needed.
    >0.7 = force search
    0.3-0.7 = let model decide (auto)
    <0.3 = skip search
    """
    score = 0.0

    # Strong temporal indicators (+0.5)
    if any(year in query.lower() for year in ['2024', '2025', '2026']):
        score += 0.5
    elif any(word in query.lower() for word in ['latest', 'recent', 'current', 'today']):
        score += 0.4

    # Event indicators (+0.3)
    if any(word in query.lower() for word in ['election', 'vote', 'winner', 'who won']):
        score += 0.3

    # Market indicators (+0.3)
    if any(word in query.lower() for word in ['price', 'stock', 'cost', 'trading']):
        score += 0.3

    # Context bonuses
    if context.get('previous_was_search'):
        score += 0.2  # Likely follow-up

    if context.get('discussing_current_events'):
        score += 0.15

    return min(score, 1.0)  # Cap at 1.0


async def execute_tool_call(function_name: str, arguments: dict, user_query: str = "") -> dict:
    """Route tool call to appropriate service (Firecrawl, Desktop Commander, or GitHub)"""

    # Route to Firecrawl for web search
    if function_name == "search_web":
        query = arguments.get("query")
        num_results = arguments.get("num_results", 10)

        logger.info(f"[WEB] Firecrawl tool call: search_web(query='{query}', num_results={num_results})")

        # Execute search with metadata
        result = await search_service.search_web(query, num_results, include_metadata=True)

        if result["success"]:
            # Use all results directly - Firecrawl returns good results by default
            results_to_use = result["results"]
            logger.info(f"[WEB] Passing all {len(results_to_use)} results to LLM")

            # Format results for LLM with STRONG emphasis on using them
            formatted_results = []
            for i, r in enumerate(results_to_use, 1):
                metadata = r.get('metadata', {})

                # Build result text with clear numbering and emphasis
                result_text = f"[Result {i}]\n"
                result_text += f"Title: {r['title']}\n"
                result_text += f"URL: {r['url']}\n"
                result_text += f"Content: {r['snippet']}\n"

                # Add metadata if available
                if metadata.get('published_date'):
                    result_text += f"Published: {metadata['published_date']}\n"
                if metadata.get('source_domain'):
                    result_text += f"Source: {metadata['source_domain']}\n"

                formatted_results.append(result_text)

            if not formatted_results:
                return {
                    "success": False,
                    "content": f"No results found for '{query}'"
                }

            # Add strong reminder to use the results
            content = f"""SEARCH COMPLETED SUCCESSFULLY for '{query}'

YOU NOW HAVE {len(formatted_results)} COMPREHENSIVE SEARCH RESULTS BELOW.
Each result includes metadata (published date, source, confidence score).
READ THEM ALL CAREFULLY and extract the answer to the user's question.

With {len(formatted_results)} results, you have multiple sources to cross-reference for accuracy.
If the snippets don't contain enough detail, say "Based on {len(formatted_results)} search results: [what you found], but I need more details. Which specific game/team/topic?"

DO NOT say "I don't have access" - you DO have access via these {len(formatted_results)} results!

RESULTS:

""" + "\n\n".join(formatted_results)

            return {
                "success": True,
                "content": content
            }
        else:
            return {
                "success": False,
                "content": f"Search failed: {result.get('error', 'Unknown error')}"
            }

    # Route to GitHub
    elif function_name.startswith("github_"):
        logger.info(f"GitHub tool call: {function_name}({arguments})")

        try:
            from app.mcp.github_client import get_github_client
            github_client = await get_github_client()
            result = await github_client.call_tool(function_name, arguments)

            if result.get("success"):
                return {
                    "success": True,
                    "content": result.get("content", "")
                }
            else:
                return {
                    "success": False,
                    "content": f"GitHub error: {result.get('error', 'Unknown error')}"
                }

        except Exception as e:
            logger.error(f"GitHub execution error: {e}")
            return {
                "success": False,
                "content": f"GitHub error: {str(e)}"
            }

    # Route to Google Cloud
    elif function_name.startswith("gcloud_"):
        logger.info(f"Google Cloud tool call: {function_name}({arguments})")

        try:
            from app.mcp.google_cloud_client import get_google_cloud_client
            gcloud_client = await get_google_cloud_client()

            result = await gcloud_client.call_tool(
                function_name,
                arguments
            )

            tool_output = result.get("content", json.dumps(result))

            return {
                "success": result.get("success", False),
                "content": tool_output
            }

        except Exception as e:
            logger.error(f"Google Cloud tool execution failed: {e}")
            return {
                "success": False,
                "content": json.dumps({
                    "error": str(e),
                    "success": False
                })
            }

    # Route all other tools to Desktop Commander
    else:
        logger.info(f"Desktop Commander tool call: {function_name}({arguments})")

        try:
            dc_client = await get_desktop_commander_client()
            result = await dc_client.call_tool(function_name, arguments)

            if result.get("success"):
                return {
                    "success": True,
                    "content": result.get("content", "")
                }
            else:
                return {
                    "success": False,
                    "content": f"Desktop Commander error: {result.get('error', 'Unknown error')}"
                }

        except Exception as e:
            logger.error(f"Desktop Commander execution error: {e}")
            return {
                "success": False,
                "content": f"Desktop Commander error: {str(e)}"
            }


async def stream_with_tool_calling(
    messages: list[dict],
    model: Optional[str],
    temperature: float,
    max_tokens: int,
):
    """Stream response with intelligent tool routing via meta-router and ReAct loop."""
    try:
        # PERFORMANCE: Start timing
        request_start = time.time()
        def log_timing(step: str):
            elapsed = time.time() - request_start
            msg = f"[TIMER] [{elapsed:.3f}s] {step}"
            print(msg)  # Force print to console
            logger.info(msg)

        log_timing("Request received")

        # Get current query and conversation history
        user_query = messages[-1]["content"] if messages else ""
        conversation_history = messages[:-1]  # All messages except current query

        log_timing("Starting tool preparation")

        # Use meta-router to intelligently select tools (NOW CACHED!)
        tools_to_use, tool_choice_param = await get_tools_for_query(
            user_query,
            conversation_history
        )

        log_timing(f"Tools loaded ({len(tools_to_use)} tools) - CACHED")

        # Log which tools are available
        print(f"\n{'='*80}")
        print(f"[TOOLS] AVAILABLE FOR THIS QUERY:")
        print(f"{'='*80}")
        if tools_to_use:
            for i, tool in enumerate(tools_to_use, 1):
                tool_name = tool.get("function", {}).get("name", "Unknown")
                print(f"   {i}. {tool_name}")
        else:
            print("   [WARNING] NO TOOLS AVAILABLE")
        print(f"{'='*80}\n")

        logger.info(f"[START] Starting ReAct loop | Tools: {len(tools_to_use)} | tool_choice: {tool_choice_param}")

        # ReAct loop: Allow multiple rounds of tool calling
        for iteration in range(MAX_TOOL_ITERATIONS):
            print(f"\n{'='*80}")
            print(f"[REACT] ITERATION {iteration + 1}/{MAX_TOOL_ITERATIONS}")
            print(f"{'='*80}")
            logger.info(f"[REACT] Iteration {iteration + 1}/{MAX_TOOL_ITERATIONS}")

            # Track tool calls for this iteration
            tool_call_buffer = {}
            chunk_count = 0
            content_count = 0

            # Determine tool_choice for this iteration
            if iteration == 0:
                # First iteration: Use meta-router decision
                current_tool_choice = tool_choice_param
                print(f"[CONFIG] Using meta-router decision: tool_choice={current_tool_choice}")
            else:
                # Subsequent iterations: Let LLM decide
                current_tool_choice = "auto"
                print(f"[CONFIG] Letting LLM decide: tool_choice={current_tool_choice}")

            print(f"[CONFIG] Available tools: {len(tools_to_use)}")
            logger.info(f"[REACT] Streaming with tools={len(tools_to_use)}, tool_choice={current_tool_choice}")

            log_timing("Starting LLM request to OpenRouter")

            # Stream LLM completion
            finish_reason = None
            first_chunk_received = False
            async for chunk in llm_service.stream_completion_with_tools(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                tools=tools_to_use if tools_to_use else None,
                tool_choice=current_tool_choice,
            ):
                chunk_count += 1

                # Log first token time (CRITICAL METRIC)
                if not first_chunk_received:
                    log_timing("[FIRST_TOKEN] RECEIVED from OpenRouter")
                    first_chunk_received = True

                if chunk_count <= 3:
                    logger.info(f"[CHUNK] Chunk #{chunk_count} received from OpenRouter")

                delta = chunk.choices[0].delta
                finish_reason = chunk.choices[0].finish_reason

                # Handle tool calls (accumulate in buffer)
                if delta.tool_calls:
                    for tool_call in delta.tool_calls:
                        index = tool_call.index
                        if index not in tool_call_buffer:
                            tool_call_buffer[index] = {
                                "id": "",
                                "function": {"name": "", "arguments": ""}
                            }

                        # Accumulate tool call data
                        if tool_call.id:
                            tool_call_buffer[index]["id"] = tool_call.id
                        if tool_call.function:
                            if tool_call.function.name:
                                tool_call_buffer[index]["function"]["name"] = tool_call.function.name
                            if tool_call.function.arguments:
                                tool_call_buffer[index]["function"]["arguments"] += tool_call.function.arguments

                # Handle regular content (stream to user)
                elif delta.content:
                    content_count += 1
                    if content_count == 1:
                        print(f"\n[RESPONSE] MODEL GENERATING RESPONSE...")
                    if content_count <= 5:
                        logger.info(f"[CONTENT] Content #{content_count}: {delta.content[:30]}...")
                    yield f"data: {json.dumps({'content': delta.content})}\n\n"

                # Check finish reason
                if finish_reason == "tool_calls":
                    print(f"\n{'='*80}")
                    print(f"[TOOL_CALL] MODEL REQUESTED {len(tool_call_buffer)} TOOL CALL(S)")
                    print(f"{'='*80}")
                    logger.info(f"[REACT] Tool calls requested: {len(tool_call_buffer)} tools")

                    # Execute all buffered tool calls
                    for index, tool_call in tool_call_buffer.items():
                        function_name = tool_call["function"]["name"]
                        arguments_str = tool_call["function"]["arguments"]

                        # Detailed logging of tool call
                        print(f"\n[TOOL_CALL] #{index + 1}:")
                        print(f"   Function: {function_name}")
                        try:
                            args_dict = json.loads(arguments_str)
                            print(f"   Arguments:")
                            for key, value in args_dict.items():
                                # Truncate long values
                                val_str = str(value)
                                if len(val_str) > 100:
                                    val_str = val_str[:100] + "..."
                                print(f"      {key}: {val_str}")
                        except:
                            print(f"   Arguments: {arguments_str[:200]}")

                        # Don't send status notifications to UI - causes JSON to appear in chat
                        # Frontend doesn't handle these properly
                        pass

                        try:
                            arguments = json.loads(arguments_str)
                            result = await execute_tool_call(function_name, arguments, user_query=user_query)

                            # Log result
                            result_preview = result["content"][:200] if len(result["content"]) > 200 else result["content"]
                            print(f"   [RESULT] {result_preview}")
                            if len(result["content"]) > 200:
                                print(f"      ... (truncated, total length: {len(result['content'])} chars)")

                            # Add tool call and result to messages
                            messages.append({
                                "role": "assistant",
                                "content": "",  # Empty string for Kimi API compatibility
                                "tool_calls": [{
                                    "id": tool_call["id"],
                                    "type": "function",
                                    "function": {
                                        "name": function_name,
                                        "arguments": arguments_str
                                    }
                                }]
                            })
                            messages.append({
                                "role": "tool",
                                "tool_call_id": tool_call["id"],
                                "content": result["content"]
                            })

                            logger.info(f"[REACT] Tool executed: {function_name}")

                        except json.JSONDecodeError as e:
                            logger.error(f"[REACT] Failed to parse tool arguments: {e}")
                            logger.error(f"[REACT] Raw arguments that failed to parse: {arguments_str}")
                            print(f"   [ERROR] JSON parsing failed: {e}")
                            print(f"   [ERROR] Raw arguments: {arguments_str[:500]}")
                            # Don't yield error to UI - just skip this tool and continue
                            # The model will get another chance in the next iteration
                        except Exception as e:
                            logger.error(f"[REACT] Tool execution error: {e}")
                            print(f"   [ERROR] Tool execution failed: {e}")
                            import traceback
                            traceback.print_exc()
                            # Add error message to context so model knows what happened
                            messages.append({
                                "role": "tool",
                                "tool_call_id": tool_call["id"],
                                "content": f"Error executing {function_name}: {str(e)}"
                            })
                            # Continue with other tools if any

                    # Break inner loop to start next ReAct iteration
                    break

                elif finish_reason == "stop":
                    print(f"\n[COMPLETE] MODEL FINISHED - Providing final answer")
                    logger.info(f"[REACT] LLM finished (no more tools needed)")
                    # LLM is done, will exit ReAct loop below
                    break
                elif finish_reason == "length":
                    print(f"\n[WARNING] MODEL HIT TOKEN LIMIT")
                    logger.warning(f"[REACT] LLM hit max_tokens limit")
                    break

            # Check if we should exit ReAct loop
            if finish_reason == "stop":
                print(f"\n{'='*80}")
                print(f"[SUCCESS] TASK COMPLETED in {iteration + 1} iteration(s)")
                print(f"{'='*80}\n")
                logger.info(f"[REACT] Task completed successfully in {iteration + 1} iterations")
                break
            elif finish_reason == "length":
                logger.warning(f"[REACT] Exiting loop: Hit token limit")
                break
            elif finish_reason != "tool_calls":
                logger.info(f"[REACT] Exiting loop: finish_reason={finish_reason}")
                break

            # More tools needed, continue to next iteration
            print(f"\n{'='*80}")
            print(f"[CONTINUE] ITERATION {iteration + 1} COMPLETE - Continuing to iteration {iteration + 2}")
            print(f"{'='*80}\n")

        # Check if we hit max iterations
        if iteration + 1 >= MAX_TOOL_ITERATIONS:
            print(f"\n[WARNING] REACHED MAX ITERATIONS ({MAX_TOOL_ITERATIONS})")
            logger.warning(f"[REACT] Reached MAX_TOOL_ITERATIONS ({MAX_TOOL_ITERATIONS})")
            # Send informative warning to user
            warning_msg = (
                f"Note: Used all {MAX_TOOL_ITERATIONS} available tool iterations. "
                f"Task may be complete, but I couldn't provide my usual summary. "
                f"Please verify the results."
            )
            yield f"data: {json.dumps({'warning': warning_msg})}\n\n"
        else:
            logger.info(f"[REACT] Stream complete after {iteration + 1} iteration(s)")

        # Send completion signal
        yield "data: [DONE]\n\n"

    except Exception as e:
        logger.error(f"[ERROR] Error in streaming: {e}")
        import traceback
        traceback.print_exc()
        error_data = json.dumps({"error": str(e)})
        yield f"data: {error_data}\n\n"


async def stream_sse_response(
    messages: list[dict],
    model: Optional[str],
    temperature: float,
    max_tokens: int,
):
    """Convert LLM stream to SSE format (legacy, without tool calling)."""
    try:
        async for chunk in llm_service.stream_completion(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        ):
            # SSE format with JSON payload
            data = json.dumps({"content": chunk})
            yield f"data: {data}\n\n"

        # Send completion signal
        yield "data: [DONE]\n\n"

    except Exception as e:
        # Send error in SSE format
        error_data = json.dumps({"error": str(e)})
        yield f"data: {error_data}\n\n"


@router.post("/completions")
async def create_completion(request: ChatRequest):
    """Create a chat completion with autonomous tool calling support."""
    logger.info(f"[TARGET] POST handler called in chat.py with {len(request.messages)} messages")

    # Convert Pydantic models to dicts
    messages = [msg.model_dump() for msg in request.messages]

    # Add system prompt if not present
    if not messages or messages[0]["role"] != "system":
        messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})

    if request.stream:
        # Use tool-enabled streaming
        return StreamingResponse(
            stream_with_tool_calling(
                messages=messages,
                model=request.model,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            }
        )
    else:
        # Non-streaming path - use meta-router for tool selection
        user_query = messages[-1]["content"] if messages else ""
        conversation_history = messages[:-1]
        
        # Use meta-router to select tools
        tools_to_use, tool_choice_param = await get_tools_for_query(
            user_query,
            conversation_history
        )
        
        logger.info(f"Available tools: {len(tools_to_use)} tools | tool_choice: {tool_choice_param}")
        logger.info(f"Available tools: {len(tools_to_use)} tools | tool_choice: {tool_choice_param}")

        # Non-streaming response with tool support
        result = await llm_service.get_completion(
            messages=messages,
            model=request.model,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            tools=tools_to_use if tools_to_use else None,
            tool_choice=tool_choice_param,
        )

        # Handle tool calls in non-streaming mode
        if "tool_calls" in result and result["tool_calls"]:
            for tool_call in result["tool_calls"]:
                function_name = tool_call.function.name
                arguments = json.loads(tool_call.function.arguments)

                # Execute tool
                tool_result = await execute_tool_call(function_name, arguments, user_query=user_query)

                # Add assistant message with tool call
                messages.append({
                    "role": "assistant",
                    "content": "",  # Empty string for Kimi API compatibility
                    "tool_calls": [{
                        "id": tool_call.id,
                        "type": "function",
                        "function": {
                            "name": function_name,
                            "arguments": tool_call.function.arguments
                        }
                    }]
                })

                # Add tool response
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": tool_result["content"]
                })

            # Get final response with tool results
            # Use "auto" after tool execution - we already have fresh data
            result = await llm_service.get_completion(
                messages=messages,
                model=request.model,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                tools=[SEARCH_TOOL],
                tool_choice="auto",
            )

        return result
