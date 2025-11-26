"""Pydantic models for conversation schemas."""
from datetime import datetime
from typing import Optional
from enum import Enum
from pydantic import BaseModel, Field
import uuid


class ConversationType(str, Enum):
    """Type of conversation/chat mode."""
    MAIN = "main"  # Standard chat with Grok coordinator
    CODING = "coding"  # Direct chat with Freya coding subagent (MiniMax-M2)
    IMAGE = "image"  # Image generation with Nano Banana Pro


class ConversationBase(BaseModel):
    """Base conversation schema"""
    title: Optional[str] = Field(None, max_length=500)
    is_pinned: bool = False
    metadata: Optional[dict] = {}
    conversation_type: ConversationType = ConversationType.MAIN


class ConversationCreate(ConversationBase):
    """Schema for creating conversation"""
    user_id: str


class ConversationUpdate(BaseModel):
    """Schema for updating conversation"""
    title: Optional[str] = Field(None, max_length=500)
    is_pinned: Optional[bool] = None


class ConversationResponse(ConversationBase):
    """Schema for conversation response"""
    id: uuid.UUID
    user_id: str
    created_at: datetime
    updated_at: datetime
    last_message_at: datetime
    message_count: int
    token_count: int
    tokens_saved: int = 0
    context_pruned_count: int = 0
    preview_text: Optional[str] = None

    class Config:
        from_attributes = True


class ConversationListItem(BaseModel):
    """Lightweight schema for conversation list"""
    id: uuid.UUID
    title: Optional[str]
    preview_text: Optional[str]
    is_pinned: bool
    last_message_at: datetime
    message_count: int
    created_at: datetime
    conversation_type: ConversationType = ConversationType.MAIN

    class Config:
        from_attributes = True


class ConversationListResponse(BaseModel):
    """Paginated conversation list response"""
    conversations: list[ConversationListItem]
    total: int
    page: int
    limit: int
    has_more: bool
