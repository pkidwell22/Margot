"""Memory extraction service - LLM-based memory extraction from conversations."""
import logging
import json
from typing import List, Dict, Any, Optional
import uuid

from app.services.llm_service import LLMService, get_llm_service
from .types import MemoryCategory

logger = logging.getLogger(__name__)


class MemoryExtractor:
    """
    LLM-based memory extraction service.

    Uses Qwen3-235B to analyze conversations and extract:
    - Semantic memories (facts, preferences, context, entities)
    - Episodic summaries (conversation summaries with importance scoring)
    - Procedural patterns (repeatable workflows from tool usage)

    Inspired by Mem0's extraction pipeline with structured JSON output.
    """

    def __init__(
        self,
        llm_service: Optional[LLMService] = None,
        extraction_model: Optional[str] = None,
    ):
        """
        Initialize memory extractor.

        Args:
            llm_service: Optional LLM service instance (creates new one if not provided)
            extraction_model: Optional model ID for extraction calls. When None,
                get_completion() uses its own default (settings.coordinator_model).
        """
        self.llm_service = llm_service or get_llm_service()
        self._extraction_model = extraction_model
        logger.info(
            "[MEMORY] MemoryExtractor using model: %s (resolved via %s)",
            extraction_model or "(default)",
            "catalog" if extraction_model else "llm_service default",
        )

    def _format_messages(self, messages: List[Dict[str, Any]]) -> str:
        """
        Format messages for LLM consumption.

        Args:
            messages: List of message dicts with role and content

        Returns:
            Formatted conversation string
        """
        formatted = []
        for msg in messages:
            role = msg.get("role", "unknown").capitalize()
            content = msg.get("content", "")
            formatted.append(f"{role}: {content}")

        return "\n".join(formatted)

    def _format_messages_with_tools(self, messages: List[Dict[str, Any]]) -> str:
        """
        Format messages including tool calls for workflow pattern detection.

        Args:
            messages: List of message dicts with role, content, and tool info

        Returns:
            Formatted conversation string with tool call annotations
        """
        formatted = []
        for msg in messages:
            role = msg.get("role", "unknown").capitalize()
            content = msg.get("content", "")
            formatted.append(f"{role}: {content}")

            # Add tool call information if present
            if msg.get("tool_calls"):
                tool_calls = msg["tool_calls"]
                if isinstance(tool_calls, list):
                    for tool_call in tool_calls:
                        formatted.append(f"  [Tool Call: {tool_call}]")
                else:
                    formatted.append(f"  [Tool Call: {tool_calls}]")

            # Add tool results if present
            if msg.get("tool_results"):
                formatted.append(f"  [Tool Result: {msg['tool_results']}]")

        return "\n".join(formatted)

    def _has_tool_calls(self, messages: List[Dict[str, Any]]) -> bool:
        """
        Check if conversation contains tool usage.

        Args:
            messages: List of message dicts

        Returns:
            True if any message contains tool calls
        """
        return any(
            msg.get("tool_calls") or msg.get("tool_results")
            for msg in messages
        )

    def _has_browser_tools(self, messages: List[Dict[str, Any]]) -> bool:
        """
        Check if conversation contains browser automation tool usage.
        
        Used to detect workflows that should get the 'browser_workflow' tag,
        enabling bidirectional memory sharing between Margot and browser agent.

        Args:
            messages: List of message dicts

        Returns:
            True if any message contains browser-related tool calls
        """
        browser_tool_patterns = [
            # Playwright/browser tools
            "browser_", "playwright_",
            # Browser agent tools
            "browser_control", "browser_navigate", "browser_click",
            "browser_type", "browser_snapshot", "browser_scroll",
            "browser_press_key", "browser_tab", "browser_wait",
            # Generic browser patterns
            "navigate", "click", "screenshot", "scrape",
            # Skill loading
            "load_browser_skill",
        ]
        
        for msg in messages:
            tool_calls = msg.get("tool_calls", [])
            if isinstance(tool_calls, str):
                tool_calls = [tool_calls]
            
            for tool_call in tool_calls:
                tool_str = str(tool_call).lower()
                if any(pattern in tool_str for pattern in browser_tool_patterns):
                    return True
            
            # Also check tool results
            tool_results = msg.get("tool_results", "")
            tool_results_str = str(tool_results).lower()
            if any(pattern in tool_results_str for pattern in browser_tool_patterns):
                return True
        
        return False

    async def extract_semantic_memories(
        self,
        messages: List[Dict[str, Any]],
        conversation_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract semantic memories (facts, preferences, context) from conversation.

        Uses LLM to identify:
        - User preferences (things they like/dislike, settings)
        - Stated facts about user (personal info, background)
        - Important context (projects, work, interests)
        - Key entities (people, places, organizations)

        Args:
            messages: List of message dicts with role and content
            conversation_id: Optional source conversation ID

        Returns:
            List of extracted memory dicts with:
                - content: Memory text
                - category: MemoryCategory value
                - confidence: Confidence score (0.0-1.0)
                - source_conversation_id: Source conversation (if provided)

        Example:
            [
                {
                    "content": "User prefers FastAPI for backend development",
                    "category": "preference",
                    "confidence": 0.95
                },
                {
                    "content": "User is building Margot AI assistant",
                    "category": "context",
                    "confidence": 1.0
                }
            ]
        """
        if not messages or len(messages) < 2:
            logger.debug("Not enough messages for semantic extraction")
            return []

        # Format conversation
        conversation_text = self._format_messages(messages)

        # Create extraction prompt
        extraction_prompt = f"""Analyze this conversation and extract semantic memories about the user.

Conversation:
{conversation_text}

Extract structured memories as JSON. Only extract clear, verifiable information.
Avoid redundant or obvious information. Focus on facts, preferences, context, and entities.

Categories:
- preference: User preferences, likes, dislikes, settings
- fact: Factual information about the user (background, skills, work)
- context: Important context (projects, goals, interests)
- entity: People, places, organizations mentioned

Return JSON in this exact format:
{{
    "semantic_memories": [
        {{
            "content": "User prefers concise responses",
            "category": "preference",
            "confidence": 0.9
        }},
        {{
            "content": "User works as a software engineer",
            "category": "fact",
            "confidence": 1.0
        }}
    ]
}}

If no clear memories found, return: {{"semantic_memories": []}}
"""

        try:
            # Call LLM for extraction
            response = await self.llm_service.get_completion(
                messages=[
                    {
                        "role": "system",
                        "content": "You are a memory extraction specialist. Extract only clear, verifiable information. Return valid JSON only."
                    },
                    {
                        "role": "user",
                        "content": extraction_prompt
                    }
                ],
                model=self._extraction_model,
                temperature=0.3,  # Lower temperature for more consistent extraction
                max_tokens=2000
            )

            content = response.get("content", "")

            # Parse JSON response
            try:
                # Try to find JSON in the response
                json_start = content.find("{")
                json_end = content.rfind("}") + 1
                if json_start >= 0 and json_end > json_start:
                    json_str = content[json_start:json_end]
                    parsed = json.loads(json_str)
                else:
                    logger.warning("No JSON found in LLM response")
                    return []

                memories = parsed.get("semantic_memories", [])

                # Add source conversation ID
                if conversation_id:
                    for memory in memories:
                        memory["source_conversation_id"] = conversation_id

                logger.info(f"Extracted {len(memories)} semantic memories")
                return memories

            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse LLM response as JSON: {e}")
                logger.debug(f"Response content: {content}")
                return []

        except Exception as e:
            logger.error(f"Error during semantic memory extraction: {e}")
            return []

    async def create_episodic_summary(
        self,
        messages: List[Dict[str, Any]],
        conversation_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Generate episodic memory (conversation summary).

        Creates a concise summary of the conversation with:
        - Summary: 2-3 sentence overview
        - Key topics: List of main topics discussed
        - Importance score: 0.1-1.0 based on conversation significance

        Args:
            messages: List of message dicts
            conversation_id: Conversation ID for the summary

        Returns:
            Dict with:
                - summary: Conversation summary text
                - key_topics: List of topic strings
                - importance: Importance score (0.1-1.0)
            Returns None if conversation too short or error occurs

        Example:
            {
                "summary": "User and assistant discussed memory architecture...",
                "key_topics": ["memory", "architecture", "postgresql"],
                "importance": 0.7
            }
        """
        if not messages or len(messages) < 5:
            logger.debug(f"Conversation too short for episodic summary ({len(messages)} messages)")
            return None

        # Format conversation
        conversation_text = self._format_messages(messages)

        # Create summary prompt
        summary_prompt = f"""Summarize this conversation in 2-3 sentences.

Conversation:
{conversation_text}

Return JSON in this exact format:
{{
    "summary": "User and assistant discussed memory system architecture, focusing on PostgreSQL integration and vector embeddings.",
    "key_topics": ["memory_architecture", "postgresql", "embeddings"],
    "importance": 0.7
}}

Importance scale:
- 0.3: Casual chat, small talk
- 0.5: Standard conversation, general questions
- 0.7: Important technical discussion, problem-solving
- 0.9: Critical decision, breakthrough, or major milestone

Choose 2-5 key topics (use underscores for multi-word topics).
"""

        try:
            # Call LLM for summarization
            response = await self.llm_service.get_completion(
                messages=[
                    {
                        "role": "system",
                        "content": "You are a conversation summarization specialist. Create concise, accurate summaries. Return valid JSON only."
                    },
                    {
                        "role": "user",
                        "content": summary_prompt
                    }
                ],
                model=self._extraction_model,
                temperature=0.3,
                max_tokens=500
            )

            content = response.get("content", "")

            # Parse JSON response
            try:
                json_start = content.find("{")
                json_end = content.rfind("}") + 1
                if json_start >= 0 and json_end > json_start:
                    json_str = content[json_start:json_end]
                    summary = json.loads(json_str)
                else:
                    logger.warning("No JSON found in summary response")
                    return None

                # Validate and clamp importance score
                if "importance" in summary:
                    summary["importance"] = max(0.1, min(1.0, summary["importance"]))

                logger.info(
                    f"Created episodic summary with {len(summary.get('key_topics', []))} topics, "
                    f"importance={summary.get('importance', 0):.2f}"
                )
                return summary

            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse summary JSON: {e}")
                logger.debug(f"Response content: {content}")
                return None

        except Exception as e:
            logger.error(f"Error during episodic summary creation: {e}")
            return None

    async def identify_workflow_patterns(
        self,
        messages: List[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """
        Detect repeatable workflow patterns from conversation.

        Analyzes tool usage and conversation flow to identify workflows that could be
        reused in future conversations.

        Only extracts workflows if:
        - Conversation contains tool calls
        - Clear, repeatable pattern is evident
        - At least 2-3 distinct steps

        Args:
            messages: List of message dicts with tool call information

        Returns:
            Dict with workflow information or None if no pattern found:
                - name: Workflow name
                - description: What the workflow does
                - workflow_template: Structured workflow steps
                - tags: Categorization tags

        Example:
            {
                "name": "Google Analytics Analysis",
                "description": "Analyze GA4 data and create report",
                "workflow_template": {
                    "steps": [
                        {"action": "fetch_ga4_data", "parameters": ["property_id", "date_range"]},
                        {"action": "analyze_metrics", "focus": ["revenue", "conversions"]},
                        {"action": "generate_report", "format": "markdown"}
                    ],
                    "variables": ["property_id", "date_range"],
                    "expected_duration": "30s"
                },
                "tags": ["analytics", "reporting", "ga4"]
            }
        """
        # Only extract if conversation has tool usage
        if not self._has_tool_calls(messages):
            logger.debug("No tool calls found, skipping workflow extraction")
            return None

        if len(messages) < 5:
            logger.debug("Conversation too short for workflow pattern detection")
            return None

        # Format conversation with tool information
        conversation_text = self._format_messages_with_tools(messages)

        # Create workflow detection prompt
        workflow_prompt = f"""Analyze this conversation to identify any repeatable workflow patterns.

Conversation:
{conversation_text}

Look for:
- Sequences of tool calls that form a clear pattern
- Multi-step processes that could be reused
- Common data transformation or analysis flows

If there's a clear workflow pattern with at least 2-3 distinct steps, return JSON:
{{
    "name": "Data Analysis Workflow",
    "description": "Fetch data, analyze, and generate report",
    "workflow_template": {{
        "steps": [
            {{"action": "fetch_data", "tool": "web_search", "parameters": ["query"]}},
            {{"action": "analyze", "description": "Extract key insights"}},
            {{"action": "report", "format": "markdown"}}
        ],
        "variables": ["query", "data_source"],
        "expected_duration": "1-2 minutes"
    }},
    "tags": ["analysis", "reporting"]
}}

If NO clear workflow pattern found, return: {{"workflow": null}}

Only extract workflows that are:
- Repeatable (could apply to similar tasks)
- Multi-step (at least 2-3 steps)
- Clear and well-defined
"""

        try:
            # Call LLM for workflow detection
            response = await self.llm_service.get_completion(
                messages=[
                    {
                        "role": "system",
                        "content": "You are a workflow pattern detection specialist. Identify repeatable processes. Return valid JSON only."
                    },
                    {
                        "role": "user",
                        "content": workflow_prompt
                    }
                ],
                model=self._extraction_model,
                temperature=0.4,
                max_tokens=1500
            )

            content = response.get("content", "")

            # Parse JSON response
            try:
                json_start = content.find("{")
                json_end = content.rfind("}") + 1
                if json_start >= 0 and json_end > json_start:
                    json_str = content[json_start:json_end]
                    parsed = json.loads(json_str)
                else:
                    logger.warning("No JSON found in workflow response")
                    return None

                # Check if workflow was detected
                # LLM should return {"workflow": null} if no pattern found
                # or a workflow object with "name" field if pattern found
                if "workflow" in parsed and parsed["workflow"] is None:
                    logger.debug("No workflow pattern detected (workflow=null)")
                    return None

                # Check if we have a valid workflow with required fields
                if "name" not in parsed:
                    logger.debug("No workflow pattern detected (missing name)")
                    return None

                # Add browser_workflow tag if browser tools were used
                # This enables bidirectional memory sharing with browser agent
                if self._has_browser_tools(messages):
                    existing_tags = parsed.get("tags", [])
                    if "browser_workflow" not in existing_tags:
                        parsed["tags"] = existing_tags + ["browser_workflow"]
                        logger.info(
                            f"Added 'browser_workflow' tag for browser automation pattern"
                        )

                logger.info(f"Detected workflow pattern: {parsed.get('name')}")
                return parsed

            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse workflow JSON: {e}")
                logger.debug(f"Response content: {content}")
                return None

        except Exception as e:
            logger.error(f"Error during workflow pattern detection: {e}")
            return None
