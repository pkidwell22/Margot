"""LLM adapter layer for model-agnostic coordinator."""

from __future__ import annotations

from .base import BaseLLMAdapter
from .openrouter_chat import OpenRouterChatAdapter

__all__ = ["BaseLLMAdapter", "OpenRouterChatAdapter", "get_openrouter_adapter"]

_adapter_instance: OpenRouterChatAdapter | None = None


def get_openrouter_adapter() -> OpenRouterChatAdapter:
    """Get the shared OpenRouterChatAdapter singleton."""
    global _adapter_instance
    if _adapter_instance is None:
        from app.services.llm_service import get_llm_service

        _adapter_instance = OpenRouterChatAdapter(get_llm_service())
    return _adapter_instance
