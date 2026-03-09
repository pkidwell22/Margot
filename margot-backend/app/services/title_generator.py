"""
Conversation Title Generator

Uses a small, fast LLM to generate meaningful conversation titles
based on message content. Triggers at 2 messages (initial) and
10 messages (refined).
"""

import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Optional, List

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# Small, cheap model for title generation
TITLE_MODEL = "google/gemini-2.0-flash-lite-001"
TITLE_MAX_TOKENS = 30
TITLE_MAX_LENGTH = 60
GENERIC_TITLES = {
    "new conversation",
    "new chat",
    "chat",
    "question",
    "help",
    "help me",
    "try now",
    "browser control",
}


def clean_title(title: str) -> str:
    cleaned = re.sub(r"\s+", " ", title.strip().strip("\"'"))
    cleaned = cleaned.rstrip(" .,!?:;-")
    if len(cleaned) > TITLE_MAX_LENGTH:
        cleaned = cleaned[:TITLE_MAX_LENGTH].rstrip()
    return cleaned


def is_generic_title(title: Optional[str]) -> bool:
    if not title:
        return True

    normalized = clean_title(title).lower()
    if not normalized:
        return True
    if normalized in GENERIC_TITLES:
        return True
    if len(normalized.split()) <= 2 and any(
        word in normalized
        for word in ("help", "question", "chat", "conversation", "try")
    ):
        return True
    return False


def build_title_context(messages: List[dict]) -> str:
    visible_messages = [
        msg
        for msg in messages
        if msg.get("role") in {"user", "assistant"} and msg.get("content")
    ]
    context_parts = []
    for msg in visible_messages[:4]:
        role = msg.get("role", "user")
        content = re.sub(r"\s+", " ", str(msg.get("content", ""))).strip()[:500]
        if content:
            context_parts.append(f"{role.title()}: {content}")
    return "\n".join(context_parts)


async def generate_conversation_title(messages: List[dict]) -> Optional[str]:
    """
    Generate a concise, meaningful title for a conversation.

    Args:
        messages: List of message dicts with 'role' and 'content'

    Returns:
        Generated title string (max ~6 words) or None on failure
    """
    try:
        conversation_context = build_title_context(messages)
        if not conversation_context:
            return None

        system_prompt = """Generate a concise conversation title for a chat sidebar.

Rules:
- 3 to 7 words
- Use title case
- Be specific about the user's real goal or topic
- Prefer concrete nouns and entities over filler words
- No quotes
- No ending punctuation
- Single line only

Avoid generic titles like:
- New Chat
- Help With Code
- Try Now
- Question About Data

Good examples:
- Resume Review for AI Roles
- Codex App News Summary
- Desktop Folder Permission Sync
- Gate Depot Revenue Analysis
- LinkedIn Easy Apply Debugging"""

        user_prompt = f"Conversation:\n{conversation_context}\n\nTitle:"

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.openrouter_api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": settings.openrouter_site_url,
                    "X-Title": settings.openrouter_app_name,
                },
                json={
                    "model": TITLE_MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "max_tokens": TITLE_MAX_TOKENS,
                    "temperature": 0.3,
                },
            )

            if response.status_code != 200:
                logger.warning(f"Title generation failed: {response.status_code}")
                return None

            data = response.json()
            title = clean_title(data["choices"][0]["message"]["content"])
            if is_generic_title(title):
                logger.warning("Generated generic title, discarding: %s", title)
                return None

            logger.info(f"Generated title: {title}")
            return title

    except Exception as e:
        logger.error(f"Title generation error: {e}")
        return None


async def maybe_generate_title(
    conversation_id: str, message_count: int, messages: List[dict]
) -> Optional[str]:
    """
    Check if we should generate/update title and do so if needed.

    Triggers at:
    - 2 messages: Initial title after first user/assistant exchange
    - 10 messages: Refined title with fuller context

    Returns:
        New title if generated, None otherwise
    """
    from app.models.memory import Conversation
    from app.database import get_db_session
    from sqlalchemy import select

    if message_count not in [2, 10]:
        return None

    action = "Generating initial" if message_count == 2 else "Refining"
    logger.info(f"{action} title for conversation {conversation_id}")

    async with get_db_session() as db:
        result = await db.execute(
            select(Conversation).where(Conversation.id == uuid.UUID(conversation_id))
        )
        conversation = result.scalar_one_or_none()
        if not conversation:
            return None

        meta = dict(conversation.meta or {})
        if meta.get("title_is_manual"):
            logger.info(
                "Skipping auto-title for %s because title is manual", conversation_id
            )
            return None

        should_generate = message_count == 2 or is_generic_title(conversation.title)
        if not should_generate:
            logger.info(
                "Skipping title refinement for %s because current title is already specific",
                conversation_id,
            )
            return None

        title = await generate_conversation_title(messages)

        if title:
            conversation.title = title
            conversation.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            conversation.meta = {
                **meta,
                "title_is_manual": False,
                "title_source": "auto",
                "title_generated_at": datetime.now(timezone.utc).isoformat(),
            }
            await db.commit()
            logger.info(f"Updated title to: {title}")
            return title

    return None
