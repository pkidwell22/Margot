"""
Coding Chat Service for direct interaction with Freya coding subagent.

This service provides SSE streaming chat with MiniMax-M2, including:
- Reasoning block visibility
- Tool call streaming
- Conversation persistence
- Memory context integration
"""
import json
import logging
from typing import AsyncIterator, Optional, Dict, Any, List
from uuid import UUID, uuid4
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.services.coding_agent import CodingAgent, get_coding_agent
from app.services.coding_rag import CodingRAGSystem
from app.services.llm_service import get_llm_service
from app.models.coding_practice import PracticeSearchRequest
from app.models.conversation import ConversationType

logger = logging.getLogger(__name__)


class CodingChatService:
    """
    Chat service for direct Freya (MiniMax-M2) interaction.

    Key differences from main chat:
    - Uses MiniMax-M2 instead of Grok
    - Streams reasoning blocks for transparency
    - Focused on coding tasks
    - RAG-enhanced with best practices
    """

    def __init__(self):
        self.coding_agent = get_coding_agent()
        self.rag_system = CodingRAGSystem()
        self.llm_service = get_llm_service()

    async def stream_response(
        self,
        db: AsyncSession,
        message: str,
        user_id: str,
        conversation_id: Optional[str] = None,
        language: Optional[str] = None,
        framework: Optional[str] = None
    ) -> AsyncIterator[str]:
        """
        Stream coding subagent response with reasoning visibility.

        SSE Events:
        - status: Agent status updates
        - reasoning: Thinking process (visible to user)
        - content: Code/text response chunks
        - tool_call: Tool being executed
        - tool_result: Tool execution result
        - done: Completion with metadata

        Args:
            db: Database session
            message: User's message
            user_id: User identifier
            conversation_id: Optional existing conversation ID
            language: Target programming language
            framework: Target framework

        Yields:
            SSE-formatted event strings
        """
        try:
            # Load or create conversation
            if conversation_id:
                conv_id = UUID(conversation_id)
            else:
                conv_id = await self._create_conversation(
                    db, user_id, f"Coding: {message[:50]}..."
                )
                yield self._emit("status", {"status": "new_conversation", "conversation_id": str(conv_id)})

            yield self._emit("status", {"status": "analyzing", "detail": "Understanding your coding task..."})

            # Save user message
            await self._add_message(db, conv_id, "user", message)

            # Get conversation history
            history = await self._get_recent_messages(db, conv_id, limit=20)

            # Get relevant practices from RAG
            yield self._emit("status", {"status": "retrieving", "detail": "Finding relevant best practices..."})

            practices_response = await self.rag_system.retrieve(
                db=db,
                request=PracticeSearchRequest(
                    query=message,
                    language=language,
                    framework=framework,
                    user_id=user_id,
                    include_global=True,
                    top_k=5
                )
            )
            practices = practices_response.practices

            # Build conversation with system prompt
            conversation = self._build_conversation(
                history=history,
                practices=practices,
                current_message=message
            )

            yield self._emit("status", {"status": "thinking", "detail": "Planning approach..."})

            # Stream from MiniMax-M2
            full_response = ""
            reasoning_blocks: List[str] = []
            tool_calls_made: List[Dict] = []

            # Non-streaming for now (MiniMax-M2 reasoning works better non-streamed)
            # TODO: Implement proper streaming when OpenRouter supports it
            response = await self.llm_service.get_completion(
                messages=conversation,
                model=self.coding_agent.MODEL,
                temperature=self.coding_agent.TEMPERATURE,
                max_tokens=self.coding_agent.MAX_TOKENS,
                tools=self.coding_agent.tools,
                tool_choice="auto",
                reasoning_enabled=True
            )

            content = response.get("content", "")
            tool_calls = response.get("tool_calls")

            # Handle reasoning blocks if present
            if "reasoning_details" in response and response["reasoning_details"]:
                for rd in response["reasoning_details"]:
                    if isinstance(rd, dict) and rd.get("text"):
                        reasoning_blocks.append(rd["text"])
                        yield self._emit("reasoning", {"text": rd["text"]})

            # Handle tool calls
            if tool_calls:
                for tc in tool_calls:
                    tool_name = tc.function.name if hasattr(tc, "function") else tc["function"]["name"]
                    tool_args_str = tc.function.arguments if hasattr(tc, "function") else tc["function"]["arguments"]
                    tool_id = tc.id if hasattr(tc, "id") else tc.get("id")

                    yield self._emit("tool_call", {
                        "id": tool_id,
                        "name": tool_name,
                        "arguments": tool_args_str
                    })

                    yield self._emit("status", {"status": "tool_executing", "detail": f"Using {tool_name}..."})

                    try:
                        tool_args = json.loads(tool_args_str)
                    except json.JSONDecodeError:
                        tool_args = {}

                    result = await self.coding_agent._execute_tool(
                        tool_name=tool_name,
                        arguments=tool_args,
                        files_modified=[],
                        files_created=[],
                        tests_generated=[]
                    )

                    tool_calls_made.append({
                        "id": tool_id,
                        "name": tool_name,
                        "result": result
                    })

                    yield self._emit("tool_result", {"id": tool_id, "result": result})

            # Emit content
            if content:
                full_response = content
                yield self._emit("content", {"content": content})

            # Save assistant response with metadata
            await self._add_message(
                db, conv_id, "assistant", full_response,
                metadata={
                    "reasoning_blocks": reasoning_blocks,
                    "tool_calls": tool_calls_made,
                    "model": self.coding_agent.MODEL,
                    "practices_used": [str(p.id) for p in practices]
                }
            )

            # Update practice metrics
            for practice in practices:
                await self.rag_system.update_practice_metrics(db, practice.id, success=True)

            yield self._emit("done", {
                "conversation_id": str(conv_id),
                "reasoning_blocks": len(reasoning_blocks),
                "tool_calls": len(tool_calls_made),
                "model": self.coding_agent.MODEL
            })

        except Exception as e:
            logger.error(f"[CODING_CHAT] Error: {e}")
            yield self._emit("error", {"error": str(e)})

    def _build_conversation(
        self,
        history: List[Dict[str, Any]],
        practices: List[Any],
        current_message: str
    ) -> List[Dict[str, Any]]:
        """Build conversation with system prompt and history."""

        # Format practices section
        if practices:
            practices_section = "\n\n".join([
                f"**{p.title}** ({p.category.value})\n{p.content}"
                for p in practices[:3]  # Limit to top 3
            ])
        else:
            practices_section = "No specific practices retrieved."

        system_prompt = f"""You are Freya, an expert coding assistant powered by MiniMax-M2.

## Your Role
Provide expert coding assistance with clear reasoning and high-quality code.

## Best Practices
{practices_section}

## Available Tools
- read_file: Read file contents
- write_file: Create/modify files
- list_directory: Explore structure
- search_files: Find patterns
- execute_command: Run safe commands

## Guidelines
- Show your reasoning process clearly
- Write production-quality code
- Follow best practices above
- Be concise but thorough"""

        conversation = [{"role": "system", "content": system_prompt}]

        # Add history (preserving reasoning_details if present)
        for msg in history:
            conv_msg = {
                "role": msg["role"],
                "content": msg["content"]
            }

            # Preserve reasoning blocks from previous messages
            metadata = msg.get("metadata", {})
            if metadata and metadata.get("reasoning_blocks"):
                conv_msg["reasoning_details"] = [
                    {"type": "reasoning.text", "format": "anthropic-claude-v1", "text": block}
                    for block in metadata["reasoning_blocks"]
                ]

            conversation.append(conv_msg)

        return conversation

    async def _create_conversation(
        self,
        db: AsyncSession,
        user_id: str,
        title: str
    ) -> UUID:
        """Create a new coding conversation."""
        result = await db.execute(
            text("""
                INSERT INTO conversations (user_id, title, conversation_type)
                VALUES (:user_id, :title, 'coding')
                RETURNING id
            """),
            {"user_id": user_id, "title": title}
        )
        row = result.fetchone()
        return row[0]

    async def _add_message(
        self,
        db: AsyncSession,
        conversation_id: UUID,
        role: str,
        content: str,
        metadata: Optional[Dict] = None
    ) -> UUID:
        """Add a message to the conversation."""
        result = await db.execute(
            text("""
                INSERT INTO messages (conversation_id, role, content, metadata)
                VALUES (:conversation_id, :role, :content, :metadata)
                RETURNING id
            """),
            {
                "conversation_id": conversation_id,
                "role": role,
                "content": content,
                "metadata": json.dumps(metadata or {})
            }
        )
        row = result.fetchone()
        return row[0]

    async def _get_recent_messages(
        self,
        db: AsyncSession,
        conversation_id: UUID,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """Get recent messages from conversation."""
        result = await db.execute(
            text("""
                SELECT role, content, metadata
                FROM messages
                WHERE conversation_id = :conversation_id
                ORDER BY created_at DESC
                LIMIT :limit
            """),
            {"conversation_id": conversation_id, "limit": limit}
        )
        rows = result.fetchall()

        # Reverse to get chronological order
        messages = []
        for row in reversed(rows):
            msg = {
                "role": row.role,
                "content": row.content,
                "metadata": row.metadata if row.metadata else {}
            }
            messages.append(msg)

        return messages

    def _emit(self, event_type: str, data: Dict[str, Any]) -> str:
        """Emit SSE event."""
        return f"data: {json.dumps({'type': event_type, **data})}\n\n"


# Singleton instance
_coding_chat_service: Optional[CodingChatService] = None


def get_coding_chat_service() -> CodingChatService:
    """Get or create CodingChatService singleton."""
    global _coding_chat_service
    if _coding_chat_service is None:
        _coding_chat_service = CodingChatService()
    return _coding_chat_service
