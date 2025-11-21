"""LLM service using OpenRouter for model access."""
from openai import AsyncOpenAI
from typing import AsyncGenerator, Optional, Dict, Any, Tuple
import asyncio
import json
import hashlib
from datetime import datetime, timedelta
from app.config import settings
import logging

logger = logging.getLogger(__name__)


class LLMService:
    """LLM service using OpenRouter - OpenAI-compatible."""

    def __init__(self):
        # Use OpenRouter API - provides access to various models
        # OpenRouter API is OpenAI-compatible
        self.client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.openrouter_api_key,
            default_headers={
                "HTTP-Referer": settings.openrouter_site_url,
                "X-Title": settings.openrouter_app_name,
            }
        )

        # Prompt caching configuration
        self._prompt_cache: Dict[str, Tuple[Any, datetime]] = {}
        self.cache_enabled = settings.enable_prompt_caching
        self.cache_ttl = settings.prompt_cache_ttl
        self._cache_hits = 0
        self._cache_misses = 0

        if self.cache_enabled:
            logger.info(f"Prompt caching enabled (TTL: {self.cache_ttl}s)")

    def _cache_key(self, messages: list, model: str, temperature: float) -> str:
        """Generate cache key from request parameters."""
        cache_data = {
            "messages": messages,
            "model": model,
            "temperature": temperature
        }
        return hashlib.sha256(json.dumps(cache_data, sort_keys=True).encode()).hexdigest()

    def _get_cached_response(self, cache_key: str) -> Optional[Any]:
        """Retrieve cached response if valid."""
        if not self.cache_enabled:
            return None

        if cache_key in self._prompt_cache:
            response, timestamp = self._prompt_cache[cache_key]
            if datetime.now() - timestamp < timedelta(seconds=self.cache_ttl):
                self._cache_hits += 1
                logger.debug(f"Cache hit for key {cache_key[:8]}...")
                return response
            else:
                # Expired - remove from cache
                del self._prompt_cache[cache_key]

        self._cache_misses += 1
        return None

    def _cache_response(self, cache_key: str, response: Any):
        """Cache a response with timestamp."""
        if self.cache_enabled:
            self._prompt_cache[cache_key] = (response, datetime.now())
            logger.debug(f"Cached response for key {cache_key[:8]}...")

    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache performance statistics."""
        total_entries = len(self._prompt_cache)
        valid_entries = sum(
            1 for _, (_, timestamp) in self._prompt_cache.items()
            if datetime.now() - timestamp < timedelta(seconds=self.cache_ttl)
        )

        total_requests = self._cache_hits + self._cache_misses
        hit_rate = (self._cache_hits / total_requests * 100) if total_requests > 0 else 0

        return {
            "enabled": self.cache_enabled,
            "total_entries": total_entries,
            "valid_entries": valid_entries,
            "ttl_seconds": self.cache_ttl,
            "cache_hits": self._cache_hits,
            "cache_misses": self._cache_misses,
            "hit_rate_percent": round(hit_rate, 2)
        }

    async def stream_completion(
        self,
        messages: list[dict],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        tools: Optional[list] = None,
        tool_choice: Optional[str] = None,
        reasoning_enabled: bool = True,
    ) -> AsyncGenerator[str, None]:
        """
        Stream completion from OpenRouter API.

        Args:
            messages: List of message dicts with role and content
            model: Model identifier (e.g., "openai/gpt-oss-120b", "anthropic/claude-3-opus")
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            tools: List of tool definitions for function calling
            tool_choice: How to choose tools ("auto", "required", or specific function)
            reasoning_enabled: Enable reasoning mode for models that support it (e.g., Grok)

        Yields:
            Text chunks from the model
        """
        if model is None:
            model = settings.coordinator_model
        if temperature is None:
            temperature = settings.default_temperature
        if max_tokens is None:
            max_tokens = settings.default_max_tokens

        try:
            # Build request parameters
            params = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": True,
            }

            # Add tools if provided
            if tools:
                params["tools"] = tools
                if tool_choice:
                    params["tool_choice"] = tool_choice

            stream = await self.client.chat.completions.create(**params)

            async for chunk in stream:
                if chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

                # Allow event loop to handle other tasks
                await asyncio.sleep(0)

        except Exception as e:
            # Handle errors gracefully
            yield f"\n\n[Error: {str(e)}]"

    async def stream_completion_with_tools(
        self,
        messages: list[dict],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        tools: Optional[list] = None,
        tool_choice: Optional[str] = None,
        reasoning_enabled: bool = True,
        parallel_tool_calls: bool = True,
    ):
        """
        Stream completion with tool call support.
        Yields full chunks for tool call detection.
        Supports reasoning mode for models like Grok.

        Args:
            messages: List of message dicts with role and content
            model: Model identifier
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            tools: List of tool definitions for function calling
            tool_choice: How to choose tools ("auto", "required", or specific function)
            reasoning_enabled: Enable reasoning mode for models that support it
            parallel_tool_calls: If True, allows model to call multiple tools in parallel.
                               Defaults to True for efficiency with Grok 4.1 Fast.
        """
        if model is None:
            model = settings.coordinator_model
        if temperature is None:
            temperature = settings.default_temperature
        if max_tokens is None:
            max_tokens = settings.default_max_tokens

        try:
            # Build request parameters
            params = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": True,
                "parallel_tool_calls": parallel_tool_calls,
            }

            # Add tools if provided
            if tools:
                params["tools"] = tools
                if tool_choice:
                    params["tool_choice"] = tool_choice

            stream = await self.client.chat.completions.create(**params)

            async for chunk in stream:
                yield chunk
                await asyncio.sleep(0)

        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"[LLM ERROR] Exception during completion:")
            logger.error(f"  Model: {model}")
            logger.error(f"  Error Type: {type(e).__name__}")
            logger.error(f"  Error: {str(e)}")
            if hasattr(e, '__dict__'):
                logger.error(f"  Error details: {e.__dict__}")
            raise e

    async def get_completion(
        self,
        messages: list[dict],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        tools: Optional[list] = None,
        tool_choice: Optional[str] = None,
        reasoning_enabled: bool = True,
        parallel_tool_calls: bool = True,
    ) -> dict:
        """
        Get non-streaming completion with prompt caching support.
        Supports reasoning mode for models like Grok.

        Args:
            messages: List of message dicts with role and content
            model: Model identifier
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            tools: List of tool definitions for function calling
            tool_choice: How to choose tools ("auto", "required", or specific function)
            reasoning_enabled: Enable reasoning mode for models that support it
            parallel_tool_calls: If True, allows model to call multiple tools in parallel.
                               Defaults to True for efficiency with Grok 4.1 Fast.

        Returns:
            Dict with content, model, usage info, and tool_calls if any
        """
        if model is None:
            model = settings.coordinator_model
        if temperature is None:
            temperature = settings.default_temperature
        if max_tokens is None:
            max_tokens = settings.default_max_tokens

        # Check cache (only for non-tool calls to keep it simple)
        cache_key = self._cache_key(messages, model, temperature)
        if not tools:  # Only cache simple completions, not tool calls
            cached = self._get_cached_response(cache_key)
            if cached:
                logger.info(f"Cache hit for model {model}")
                return cached

        # Build request parameters
        params = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
            "reasoning_enabled": reasoning_enabled,
            "parallel_tool_calls": parallel_tool_calls,
        }

        # Add tools if provided
        if tools:
            params["tools"] = tools
            if tool_choice:
                params["tool_choice"] = tool_choice

        response = await self.client.chat.completions.create(**params)

        result = {
            "content": response.choices[0].message.content,
            "model": response.model,
            "usage": {
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens,
            },
        }

        # Add tool calls if present
        if response.choices[0].message.tool_calls:
            result["tool_calls"] = response.choices[0].message.tool_calls

        # Cache response (only for non-tool calls)
        if not tools:
            self._cache_response(cache_key, result)

        return result


# Create shared singleton instance for use across the application
# This ensures cache statistics are shared across all routers
_llm_service_instance: Optional[LLMService] = None


def get_llm_service() -> LLMService:
    """Get the shared LLM service instance."""
    global _llm_service_instance
    if _llm_service_instance is None:
        _llm_service_instance = LLMService()
    return _llm_service_instance
