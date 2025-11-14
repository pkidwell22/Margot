"""LLM service using Kimi Direct API (Moonshot) for better cost efficiency."""
from openai import AsyncOpenAI
from typing import AsyncGenerator, Optional
import asyncio
import json
from app.config import settings


class LLMService:
    """LLM service using Kimi Direct API (Moonshot) - OpenAI-compatible."""

    def __init__(self):
        # Use Kimi Direct API - 2.5-4.7x cheaper than OpenRouter
        # Moonshot API is OpenAI-compatible, so no other changes needed
        self.client = AsyncOpenAI(
            base_url="https://api.moonshot.ai/v1",
            api_key=settings.moonshot_api_key,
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
        Stream completion from Kimi Direct API.

        Args:
            messages: List of message dicts with role and content
            model: Model identifier (e.g., "moonshot-v1-32k", "moonshot-v1-128k")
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
