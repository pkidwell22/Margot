"""Meta-router service for intelligent tool selection using LLM reasoning."""
import logging
import json
from typing import List, Dict, Any, Optional
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)

META_ROUTER_PROMPT = """You are a tool selection specialist. Given a user query and conversation context, determine which tools are needed.

Available tool categories:
- WEB_SEARCH: For current events, news, prices, anything after April 2024
- FILE_SYSTEM: For local files, code analysis, file operations, terminal commands
- GITHUB: For GitHub operations, code search, repository management
- NONE: For general knowledge, math, casual conversation

Rules:
1. WEB_SEARCH if:
   - Query mentions dates (2024, 2025, "latest", "recent")
   - Query asks about events, elections, sports results, news
   - Query asks for current prices, stocks, weather
   - User explicitly requests search ("search for", "look up", "find out", "you can search")

2. FILE_SYSTEM if:
   - Query contains file paths (/Users/..., ~/..., C:\\...)
   - Query mentions "my files", "my code", "my project", "my desktop"
   - Query says "read", "list", "analyze", "look at" + files/code
   - Query asks to run commands or scripts

3. GITHUB if:
   - Query mentions "GitHub", "repo", "repository", "pull request", "PR"
   - Query asks about "starred repos", "my repos", "GitHub code"
   - Query says "search GitHub", "find on GitHub", "GitHub MCP"
   - Query asks to create/update repos, issues, PRs
   - User explicitly says "use GitHub MCP" or "check GitHub"

4. NONE if:
   - General knowledge (capitals, history, science)
   - Math calculations
   - Casual conversation ("hi", "hello", "how are you")
   - Explanations of concepts

You can select multiple categories if needed (e.g., GITHUB + WEB_SEARCH).

Respond with ONLY a JSON object (no markdown, no code blocks):
{
  "tools": ["GITHUB"],
  "confidence": 0.95,
  "reasoning": "User explicitly requested GitHub MCP to check starred repos"
}"""


class MetaRouter:
    """Intelligent tool selection using LLM reasoning."""
    
    def __init__(self):
        self.llm = LLMService()
        self._cache = {}  # Simple in-memory cache
    
    async def select_tools(
        self,
        query: str,
        conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> Dict[str, Any]:
        """
        Use LLM to intelligently select which tools are needed.
        
        Args:
            query: Current user query
            conversation_history: Recent conversation messages (optional)
        
        Returns:
            {
                "tools": ["WEB_SEARCH", "FILE_SYSTEM"],
                "confidence": 0.95,
                "reasoning": "explanation"
            }
        """
        # Check cache first
        cache_key = self._make_cache_key(query, conversation_history)
        if cache_key in self._cache:
            logger.info(f"[TARGET] Meta-router cache hit for: {query[:50]}...")
            return self._cache[cache_key]
        
        # Build context from recent conversation
        context = ""
        if conversation_history and len(conversation_history) > 0:
            recent = conversation_history[-3:]  # Last 3 messages for context
            context_parts = []
            for msg in recent:
                role = msg.get('role', 'unknown')
                content = msg.get('content', '')
                if content:
                    # Truncate long messages
                    content_preview = content[:200] + "..." if len(content) > 200 else content
                    context_parts.append(f"{role}: {content_preview}")
            context = "\n".join(context_parts)
        
        # Construct prompt
        messages = [
            {"role": "system", "content": META_ROUTER_PROMPT},
            {"role": "user", "content": f"""Conversation context:
{context if context else "No prior context"}

Current query: {query}

Which tools are needed? Respond with ONLY the JSON object."""}
        ]
        
        try:
            # Get routing decision from LLM
            logger.info(f"[META] Meta-router analyzing: {query[:80]}...")
            
            response = await self.llm.get_completion(
                messages=messages,
                model="openrouter/polaris-alpha",  # Fast, cheap routing model
                temperature=0.1,  # Low temp for consistent routing
                max_tokens=200,
            )
            
            # Parse JSON response
            content = response.get("content", "{}")
            
            # Strip markdown code blocks if present
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()
            
            content = content.strip()
            
            # Parse JSON
            decision = json.loads(content)
            
            # Validate structure
            if "tools" not in decision:
                logger.warning(f"Meta-router response missing 'tools' key: {content}")
                return self._fallback_routing(query)
            
            if "confidence" not in decision:
                decision["confidence"] = 0.7  # Default confidence
            
            if "reasoning" not in decision:
                decision["reasoning"] = "No reasoning provided"
            
            logger.info(f"[OK] Meta-router: {decision['tools']} (confidence: {decision['confidence']:.2f})")
            logger.info(f"   - Reasoning: {decision['reasoning']}")
            
            # Cache the decision
            self._cache[cache_key] = decision
            
            return decision
            
        except json.JSONDecodeError as e:
            logger.error(f"Meta-router JSON parse error: {e}")
            logger.error(f"Content was: {content}")
            return self._fallback_routing(query)
        except Exception as e:
            logger.error(f"Meta-router failed: {e}, falling back to pattern matching")
            return self._fallback_routing(query)
    
    def _make_cache_key(self, query: str, conversation_history: Optional[List[Dict]]) -> str:
        """Create cache key from query and recent context."""
        # Use query + last message role for cache key
        last_role = ""
        if conversation_history and len(conversation_history) > 0:
            last_role = conversation_history[-1].get('role', '')
        
        return f"{query.lower()}_{last_role}"
    
    def _fallback_routing(self, query: str) -> Dict[str, Any]:
        """Fallback to simple pattern matching if LLM routing fails."""
        logger.warning(f"Using fallback routing for: {query[:50]}...")

        query_lower = query.lower()
        tools = []

        # Check for GitHub indicators
        github_patterns = [
            'github', 'repo', 'repository', 'pull request', 'pr',
            'starred', 'my repos', 'github mcp', 'github code',
            'create repo', 'search github', 'github issues'
        ]
        if any(p in query_lower for p in github_patterns):
            tools.append("GITHUB")

        # Check for web search indicators
        web_patterns = [
            '2024', '2025', '2026',
            'latest', 'recent', 'current', 'now', 'today',
            'search', 'look up', 'find out', 'you can search',
            'election', 'news', 'price', 'stock'
        ]
        if any(p in query_lower for p in web_patterns):
            tools.append("WEB_SEARCH")

        # Check for file system indicators
        import re
        file_path_patterns = [
            r'/[Uu]sers/\w+',
            r'~/[\w/]+',
            r'C:\\',
            r'D:\\',
        ]

        has_file_path = any(re.search(pattern, query) for pattern in file_path_patterns)

        file_patterns = ['my file', 'my code', 'my project', 'my desktop', 'my backend',
                        'read file', 'list directory', 'look at']
        has_file_mention = any(p in query_lower for p in file_patterns)

        if has_file_path or has_file_mention:
            tools.append("FILE_SYSTEM")

        if not tools:
            tools = ["NONE"]

        return {
            "tools": tools,
            "confidence": 0.5,
            "reasoning": "Fallback pattern matching (meta-router failed)"
        }
