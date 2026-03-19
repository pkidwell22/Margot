"""OpenRouter chat-completions adapter with normalization (AGNOSTIC-103).

Wraps LLMService, translates profile capabilities into OpenRouter request
parameters, and normalizes raw OpenAI-compatible responses into canonical
NormalizedLLMChunk / NormalizedLLMResult shapes.
"""

from __future__ import annotations

import logging
from typing import Any, AsyncGenerator

from ..types import (
    CoordinatorRuntimeConfig,
    ModelProfile,
    NormalizedLLMChunk,
    NormalizedLLMResult,
)
from .base import BaseLLMAdapter

logger = logging.getLogger(__name__)


class OpenRouterChatAdapter(BaseLLMAdapter):
    """Adapter for OpenRouter's OpenAI-compatible chat-completions API.

    Composes an LLMService instance internally. Translates profile-driven
    capabilities into request parameters and normalizes responses.
    """

    def __init__(self, llm_service: Any, debug: bool = False):
        """
        Args:
            llm_service: An LLMService instance to delegate API calls to.
            debug: If True, stores last raw event on _debug_last_raw_event.
        """
        self._llm = llm_service
        self._debug = debug
        self._debug_last_raw_event: Any = None

    async def stream_with_tools(
        self,
        *,
        messages: list[dict],
        profile: ModelProfile,
        runtime_config: CoordinatorRuntimeConfig,
        tools: list[dict] | None = None,
        tool_choice: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> AsyncGenerator[NormalizedLLMChunk, None]:
        """Stream completion with tool support, yielding normalized chunks."""
        # Gate capabilities
        effective_tools = tools if profile.supports_tool_calls else None
        effective_tool_choice = tool_choice if effective_tools else None
        effective_response_format = (
            response_format if profile.supports_structured_output else None
        )

        # Build reasoning extra_body from profile
        extra_body = self._build_extra_body(
            profile, runtime_config.reasoning_enabled, runtime_config.reasoning_level
        )

        async for chunk in self._llm.stream_completion_with_tools(
            messages=messages,
            model=profile.model_id,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=effective_tools,
            tool_choice=effective_tool_choice,
            reasoning_enabled=False,  # We handle reasoning via extra_body
            response_format=effective_response_format,
            extra_body=extra_body,
            include_stream_usage=profile.supports_stream_usage,
        ):
            if self._debug:
                self._debug_last_raw_event = chunk

            yield self._normalize_chunk(chunk)

    async def complete(
        self,
        *,
        messages: list[dict],
        profile: ModelProfile,
        runtime_config: CoordinatorRuntimeConfig,
        tools: list[dict] | None = None,
        tool_choice: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> NormalizedLLMResult:
        """Get non-streaming completion, returning normalized result."""
        # Gate capabilities
        effective_tools = tools if profile.supports_tool_calls else None
        effective_tool_choice = tool_choice if effective_tools else None
        effective_response_format = (
            response_format if profile.supports_structured_output else None
        )

        # Build reasoning extra_body from profile
        extra_body = self._build_extra_body(
            profile, runtime_config.reasoning_enabled, runtime_config.reasoning_level
        )

        result = await self._llm.get_completion(
            messages=messages,
            model=profile.model_id,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=effective_tools,
            tool_choice=effective_tool_choice,
            reasoning_enabled=False,  # We handle reasoning via extra_body
            response_format=effective_response_format,
            extra_body=extra_body,
        )

        return self._normalize_result(result)

    # --- Private helpers ---

    @staticmethod
    def _build_extra_body(
        profile: ModelProfile,
        reasoning_enabled: bool,
        reasoning_level: str = "default",
    ) -> dict | None:
        """Translate reasoning toggle based on profile.reasoning_mode.

        Returns extra_body dict for OpenRouter, or None if no special
        parameters are needed.

        Priority: explicit reasoning_level (non-default) takes precedence
        over the boolean toggle when the model supports levels.
        """
        if profile.reasoning_mode != "openrouter_reasoning":
            return None

        # New path: explicit reasoning level (takes priority)
        if reasoning_level != "default" and profile.supports_reasoning_levels:
            if reasoning_level == "none":
                return {"reasoning": {"enabled": False}}
            return {"reasoning": {"effort": reasoning_level}}

        # Legacy path: boolean toggle (unchanged behavior)
        return {"reasoning": {"enabled": reasoning_enabled}}

    @staticmethod
    def _normalize_chunk(chunk: Any) -> NormalizedLLMChunk:
        """Normalize a raw OpenAI-compatible streaming chunk.

        Single-pass, no copies of large data.
        """
        choice = chunk.choices[0] if chunk.choices else None

        content_delta = None
        tool_call_deltas: list[dict] = []
        finish_reason = None

        if choice:
            delta = choice.delta
            finish_reason = choice.finish_reason

            if delta and delta.content:
                content_delta = delta.content

            if delta and delta.tool_calls:
                for tc in delta.tool_calls:
                    tc_dict: dict[str, Any] = {"index": tc.index}
                    if tc.id:
                        tc_dict["id"] = tc.id
                    if tc.function:
                        func: dict[str, Any] = {}
                        if tc.function.name:
                            func["name"] = tc.function.name
                        if tc.function.arguments:
                            func["arguments"] = tc.function.arguments
                        if func:
                            tc_dict["function"] = func
                    tool_call_deltas.append(tc_dict)

        # Usage from final chunk
        usage = None
        if hasattr(chunk, "usage") and chunk.usage:
            usage = {
                "prompt_tokens": chunk.usage.prompt_tokens or 0,
                "completion_tokens": chunk.usage.completion_tokens or 0,
            }
            if hasattr(chunk.usage, "total_tokens") and chunk.usage.total_tokens:
                usage["total_tokens"] = chunk.usage.total_tokens

        # Provider metadata (OpenRouter-specific)
        provider_metadata = None
        if hasattr(chunk, "x_openrouter") and chunk.x_openrouter:
            provider_metadata = {"x_openrouter": chunk.x_openrouter}

        return NormalizedLLMChunk(
            content_delta=content_delta,
            tool_call_deltas=tool_call_deltas,
            finish_reason=finish_reason,
            usage=usage,
            provider_metadata=provider_metadata,
        )

    @staticmethod
    def _normalize_result(result: dict) -> NormalizedLLMResult:
        """Normalize a non-streaming completion result dict.

        Expects the dict shape returned by LLMService.get_completion():
        {"content": str, "model": str, "usage": dict, "tool_calls": [...]}
        """
        tool_calls: list[dict] = []
        if "tool_calls" in result and result["tool_calls"]:
            for tc in result["tool_calls"]:
                # OpenAI tool call objects -> dicts
                if hasattr(tc, "id"):
                    tool_calls.append({
                        "id": tc.id,
                        "type": getattr(tc, "type", "function"),
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    })
                else:
                    # Already a dict
                    tool_calls.append(tc)

        return NormalizedLLMResult(
            content=result.get("content"),
            tool_calls=tool_calls,
            finish_reason=result.get("finish_reason"),
            usage=result.get("usage", {}),
            provider_metadata={"model": result.get("model")},
        )
