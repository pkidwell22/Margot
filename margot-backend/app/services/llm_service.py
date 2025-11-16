"""LLM service using OpenRouter for model access."""
from openai import AsyncOpenAI
from typing import AsyncGenerator, Optional
import asyncio
import json
from app.config import settings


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

    async def stream_completion(
        self,
        messages: list[dict],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        tools: Optional[list] = None,
        tool_choice: Optional[str] = None,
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
    ):
        """
        Stream completion with tool call support.
        Yields full chunks for tool call detection.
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
    ) -> dict:
        """
        Get non-streaming completion with tool support.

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

        return result
