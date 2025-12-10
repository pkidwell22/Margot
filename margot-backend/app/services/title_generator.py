"""
Conversation Title Generator

Uses a small, fast LLM to generate meaningful conversation titles
based on message content. Triggers at 2 messages (initial) and
10 messages (refined).
"""

import logging
import httpx
from typing import Optional, List

from app.config import settings

logger = logging.getLogger(__name__)

# Small, cheap model for title generation (~$0.0375/1M tokens)
TITLE_MODEL = "google/gemini-flash-1.5-8b"
TITLE_MAX_TOKENS = 30


async def generate_conversation_title(
    messages: List[dict]
) -> Optional[str]:
    """
    Generate a concise, meaningful title for a conversation.

    Args:
        messages: List of message dicts with 'role' and 'content'

    Returns:
        Generated title string (max ~6 words) or None on failure
    """
    try:
        # Build context from messages (truncate long content)
        context_parts = []
        for msg in messages[:10]:
            role = msg.get("role", "user")
            content = msg.get("content", "")[:500]
            context_parts.append(f"{role}: {content}")

        conversation_context = "\n".join(context_parts)

        system_prompt = """Generate a brief, descriptive title for this conversation (max 6 words).
Capture the main topic or intent. Be specific, not generic.
Respond with ONLY the title - no quotes, no punctuation at the end, no explanation.

Good examples:
- Gate Depot October Revenue Analysis
- Debug Python Import Error
- Sora Video Mountain Sunset
- React Component Refactoring
- Research Climate Policy Impact

Bad examples:
- New Conversation
- Help with Code
- Question About Data
- Chat"""

        user_prompt = f"Conversation:\n{conversation_context}\n\nTitle:"

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.openrouter_api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": settings.openrouter_site_url,
                    "X-Title": settings.openrouter_app_name
                },
                json={
                    "model": TITLE_MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    "max_tokens": TITLE_MAX_TOKENS,
                    "temperature": 0.3
                }
            )

            if response.status_code != 200:
                logger.warning(f"Title generation failed: {response.status_code}")
                return None

            data = response.json()
            title = data["choices"][0]["message"]["content"].strip()

            # Clean up
            title = title.strip('"\'')
            title = title.rstrip('.')
            title = title[:60]

            logger.info(f"Generated title: {title}")
            return title

    except Exception as e:
        logger.error(f"Title generation error: {e}")
        return None


async def maybe_generate_title(
    conversation_id: str,
    message_count: int,
    messages: List[dict]
) -> Optional[str]:
    """
    Check if we should generate/update title and do so if needed.

    Triggers at:
    - 2 messages: Initial title after first user/assistant exchange
    - 10 messages: Refined title with fuller context

    Returns:
        New title if generated, None otherwise
    """
    from app.services.conversation_service import update_conversation_title
    from app.database import get_db_session

    if message_count not in [2, 10]:
        return None

    action = "Generating initial" if message_count == 2 else "Refining"
    logger.info(f"{action} title for conversation {conversation_id}")

    title = await generate_conversation_title(messages)

    if title:
        async with get_db_session() as db:
            success = await update_conversation_title(db, conversation_id, title)
            if success:
                logger.info(f"Updated title to: {title}")
                return title

    return None
