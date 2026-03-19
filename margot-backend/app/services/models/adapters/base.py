"""Abstract base adapter for LLM providers (AGNOSTIC-103)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, AsyncGenerator

from ..types import (
    CoordinatorRuntimeConfig,
    ModelProfile,
    NormalizedLLMChunk,
    NormalizedLLMResult,
)


class BaseLLMAdapter(ABC):
    """Abstract interface for normalized LLM interaction.

    Adapters translate between profile-driven requests and
    provider-specific API calls, normalizing responses into
    canonical chunk/result shapes.
    """

    @abstractmethod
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
        """Stream a completion with tool support, yielding normalized chunks."""
        ...  # pragma: no cover

    @abstractmethod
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
        """Get a non-streaming completion, returning a normalized result."""
        ...  # pragma: no cover
