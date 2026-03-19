"""LLM service using OpenRouter for model access."""
from openai import AsyncOpenAI
from typing import AsyncGenerator, Optional
import asyncio
import time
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

        logger.info("LLMService initialized - using OpenRouter's automatic prompt caching")

    async def stream_completion(
        self,
        messages: list[dict],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        tools: Optional[list] = None,
        tool_choice: Optional[str] = None,
        reasoning_enabled: bool = False,
        extra_body: Optional[dict] = None,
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

            # Control reasoning for Grok models (OpenRouter-specific)
            if extra_body is not None:
                params["extra_body"] = extra_body
            elif "grok" in model.lower():
                params["extra_body"] = {
                    "reasoning": {"enabled": reasoning_enabled}
                }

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
        reasoning_enabled: bool = False,
        response_format: Optional[dict] = None,
        extra_body: Optional[dict] = None,
        include_stream_usage: bool = True,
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
                **({"stream_options": {"include_usage": True}} if include_stream_usage else {}),
            }

            # Add tools if provided
            if tools:
                params["tools"] = tools
                if tool_choice:
                    params["tool_choice"] = tool_choice
            if response_format:
                params["response_format"] = response_format

            # Legacy Grok check — used by non-coordinator consumers (deep research,
            # light research). Coordinator path uses adapter via profile-driven
            # extra_body instead.
            if extra_body is not None:
                params["extra_body"] = extra_body
            elif "grok" in model.lower():
                params["extra_body"] = {
                    "reasoning": {"enabled": reasoning_enabled}
                }
                logger.info(f"[LLM] Grok reasoning: {'ENABLED' if reasoning_enabled else 'DISABLED'}")

            t_create = time.time()
            stream = await self.client.chat.completions.create(**params)
            create_ms = (time.time() - t_create) * 1000
            logger.info(f"[PERF] openrouter_request_start_ms: {create_ms:.1f}ms model={model}")

            t_first_iter = time.time()
            first_yielded = False
            async for chunk in stream:
                if not first_yielded:
                    iter_ms = (time.time() - t_first_iter) * 1000
                    logger.info(f"[PERF] openrouter_first_chunk_ms: {iter_ms:.1f}ms model={model}")
                    first_yielded = True
                yield chunk
                await asyncio.sleep(0)

        except Exception as e:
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
        reasoning_enabled: bool = False,
        response_format: Optional[dict] = None,
        extra_body: Optional[dict] = None,
    ) -> dict:
        """
        Get non-streaming completion from OpenRouter.
        Supports reasoning mode for models like Grok.

        Args:
            messages: List of message dicts with role and content
            model: Model identifier
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            tools: List of tool definitions for function calling
            tool_choice: How to choose tools ("auto", "required", or specific function)
            reasoning_enabled: Enable reasoning mode for models that support it

        Returns:
            Dict with content, model, usage info, and tool_calls if any
        """
        if model is None:
            model = settings.coordinator_model
        if temperature is None:
            temperature = settings.default_temperature
        if max_tokens is None:
            max_tokens = settings.default_max_tokens

        # Build request parameters
        params = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }

        # Add tools if provided
        if tools:
            params["tools"] = tools
            if tool_choice:
                params["tool_choice"] = tool_choice
        if response_format:
            params["response_format"] = response_format

        # Legacy Grok check — used by non-coordinator consumers (deep research,
        # light research, memory extraction). Coordinator path uses adapter.
        if extra_body is not None:
            params["extra_body"] = extra_body
        elif "grok" in model.lower():
            params["extra_body"] = {
                "reasoning": {"enabled": reasoning_enabled}
            }

        try:
            response = await self.client.chat.completions.create(**params)
        except Exception as e:
            if response_format:
                raise RuntimeError(
                    "LLM response_format rejected by model or OpenRouter. "
                    "Retry without response_format."
                ) from e
            raise

        # Extract usage information (including cached tokens from OpenRouter)
        prompt_tokens = response.usage.prompt_tokens if response.usage else 0
        completion_tokens = response.usage.completion_tokens if response.usage else 0
        total_tokens = response.usage.total_tokens if response.usage else 0

        # OpenRouter provides cached_tokens when prompt caching is used
        cached_tokens = getattr(response.usage, 'cached_tokens', 0) if response.usage else 0

        # Calculate cache hit rate for this request
        cache_hit_rate = (cached_tokens / max(prompt_tokens, 1)) * 100 if prompt_tokens > 0 else 0

        # Log cache performance if we got cached tokens
        if cached_tokens > 0:
            logger.info(
                f"[CACHE] Cache hit: {cached_tokens}/{prompt_tokens} tokens ({cache_hit_rate:.1f}%)"
            )

        # Track cache performance in admin stats
        try:
            from app.routers.admin import cache_stats_history
            from datetime import datetime

            cache_stats_history.append({
                "timestamp": datetime.utcnow().isoformat(),
                "model": model,
                "prompt_tokens": prompt_tokens,
                "cached_tokens": cached_tokens,
                "completion_tokens": completion_tokens,
                "cache_hit_rate": round(cache_hit_rate, 2),
            })
        except Exception as e:
            logger.warning(f"Failed to track cache stats: {e}")

        result = {
            "content": response.choices[0].message.content,
            "model": response.model,
            "finish_reason": response.choices[0].finish_reason,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "cached_tokens": cached_tokens,
                "cache_hit_rate": round(cache_hit_rate, 2),
            },
        }

        # Add tool calls if present
        if response.choices[0].message.tool_calls:
            result["tool_calls"] = response.choices[0].message.tool_calls

        # Pass through provider reasoning fields for adapter normalization
        msg = response.choices[0].message
        if hasattr(msg, 'reasoning') and msg.reasoning:
            result["reasoning"] = msg.reasoning
        if hasattr(msg, 'reasoning_details') and msg.reasoning_details:
            result["reasoning_details"] = msg.reasoning_details
        if hasattr(msg, 'reasoning_text') and msg.reasoning_text:
            result["reasoning_text"] = msg.reasoning_text
        if hasattr(msg, 'reasoning_opaque') and msg.reasoning_opaque:
            result["reasoning_opaque"] = msg.reasoning_opaque
        if hasattr(msg, 'reasoning_content') and msg.reasoning_content:
            result["reasoning_content"] = msg.reasoning_content

        return result


# Create shared singleton instance for use across the application
_llm_service_instance: Optional[LLMService] = None


def get_llm_service() -> LLMService:
    """Get the shared LLM service instance."""
    global _llm_service_instance
    if _llm_service_instance is None:
        _llm_service_instance = LLMService()
        logger.debug("[LLM_SERVICE] Singleton instance created")
    return _llm_service_instance
