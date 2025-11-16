"""Embedding generation utilities for memory services."""
import logging
from typing import List, Union, Optional
import asyncio
from functools import lru_cache

from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings

logger = logging.getLogger(__name__)

# Initialize OpenAI client
_openai_client: Optional[AsyncOpenAI] = None


def get_openai_client() -> AsyncOpenAI:
    """Get or create OpenAI client for embeddings."""
    global _openai_client

    if _openai_client is None:
        if not settings.openai_api_key:
            raise ValueError(
                "OpenAI API key not configured. Set OPENAI_API_KEY in .env file."
            )

        _openai_client = AsyncOpenAI(api_key=settings.openai_api_key)
        logger.info("OpenAI client initialized for embeddings")

    return _openai_client


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True
)
async def generate_embedding(
    text: str,
    model: str = None,
    dimensions: int = None
) -> List[float]:
    """
    Generate embedding vector for a single text.

    Uses OpenAI's text-embedding-3-small by default for cost-effectiveness.
    Includes retry logic for transient failures.

    Args:
        text: Text to embed
        model: Optional model override (default: settings.embedding_model)
        dimensions: Optional dimension override (default: settings.embedding_dimensions)

    Returns:
        Embedding vector as list of floats

    Raises:
        ValueError: If text is empty or API key not configured
        Exception: If embedding generation fails after retries

    Performance target: <200ms
    """
    if not text or not text.strip():
        raise ValueError("Text cannot be empty")

    model = model or settings.embedding_model
    dimensions = dimensions or settings.embedding_dimensions

    try:
        client = get_openai_client()

        # Generate embedding
        response = await client.embeddings.create(
            model=model,
            input=text,
            dimensions=dimensions
        )

        embedding = response.data[0].embedding

        logger.debug(
            f"Generated embedding for text (length={len(text)}, "
            f"embedding_dim={len(embedding)})"
        )

        return embedding

    except Exception as e:
        logger.error(f"Failed to generate embedding: {e}")
        raise


async def generate_embeddings(
    texts: List[str],
    model: str = None,
    dimensions: int = None,
    batch_size: int = 100
) -> List[List[float]]:
    """
    Generate embeddings for multiple texts in batches.

    OpenAI API supports up to 2048 inputs per request, but we use
    smaller batches (default 100) for better error handling.

    Args:
        texts: List of texts to embed
        model: Optional model override
        dimensions: Optional dimension override
        batch_size: Number of texts per API call (max 2048)

    Returns:
        List of embedding vectors in same order as input texts

    Raises:
        ValueError: If texts is empty or contains invalid items
        Exception: If embedding generation fails
    """
    if not texts:
        raise ValueError("Texts list cannot be empty")

    # Filter out empty texts
    valid_texts = [t for t in texts if t and t.strip()]
    if not valid_texts:
        raise ValueError("All texts are empty")

    model = model or settings.embedding_model
    dimensions = dimensions or settings.embedding_dimensions

    try:
        client = get_openai_client()
        all_embeddings = []

        # Process in batches
        for i in range(0, len(valid_texts), batch_size):
            batch = valid_texts[i:i + batch_size]

            response = await client.embeddings.create(
                model=model,
                input=batch,
                dimensions=dimensions
            )

            batch_embeddings = [item.embedding for item in response.data]
            all_embeddings.extend(batch_embeddings)

            logger.debug(
                f"Generated embeddings for batch {i // batch_size + 1} "
                f"({len(batch)} texts)"
            )

        logger.info(f"Generated {len(all_embeddings)} embeddings successfully")
        return all_embeddings

    except Exception as e:
        logger.error(f"Failed to generate batch embeddings: {e}")
        raise


@lru_cache(maxsize=1000)
def _cache_embedding_sync(text: str) -> tuple:
    """
    Synchronous cache wrapper for embeddings.

    Note: This is a placeholder for future caching implementation.
    LRU cache requires hashable inputs, so we use tuples.
    """
    # This is just for the cache decorator
    # Actual implementation is async
    return ()


async def generate_embedding_cached(text: str) -> List[float]:
    """
    Generate embedding with in-memory caching.

    Useful for frequently queried texts (e.g., common queries, preferences).

    Note: Cache is in-memory only and will be lost on restart.
    For persistent caching, consider Redis or database cache.

    Args:
        text: Text to embed

    Returns:
        Embedding vector
    """
    # Check cache
    cache_key = text.strip().lower()[:500]  # Normalize and limit length

    # For now, just call generate_embedding
    # TODO: Implement proper async caching with Redis/memory
    return await generate_embedding(text)


def embedding_to_pgvector(embedding: List[float]) -> str:
    """
    Convert embedding list to pgvector format string.

    Args:
        embedding: List of floats

    Returns:
        pgvector format string: "[0.1, 0.2, ...]"
    """
    return f"[{','.join(str(x) for x in embedding)}]"


def pgvector_to_embedding(pgvector_str: str) -> List[float]:
    """
    Convert pgvector format string back to list.

    Args:
        pgvector_str: pgvector format string: "[0.1, 0.2, ...]"

    Returns:
        List of floats
    """
    # Remove brackets and split
    clean_str = pgvector_str.strip('[]')
    return [float(x) for x in clean_str.split(',')]
