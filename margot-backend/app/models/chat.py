"""Pydantic models for chat functionality."""
from typing import Literal, Optional
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """A single message in a conversation."""
    role: Literal["user", "assistant", "system"]
    content: str


class ChatRequest(BaseModel):
    """Request model for chat completions."""
    messages: list[ChatMessage]
    model: Optional[str] = None
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(default=4096, gt=0)
    stream: bool = True


class ChatResponse(BaseModel):
    """Response model for chat completions (non-streaming)."""
    content: str
    model: str
    finish_reason: str
    usage: dict
