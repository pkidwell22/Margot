"""Pydantic models for conversation schemas."""

from datetime import datetime
from typing import Optional
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field
import uuid


class ConversationType(str, Enum):
    """Type of conversation/chat mode."""

    MAIN = "main"  # Standard chat with Grok coordinator
    CODING = "coding"  # Legacy coding conversation type retained for compatibility
    IMAGE = "image"  # Image generation with Nano Banana Pro
    VIDEO = "video"  # Video generation with Veo/Sora
    RESEARCH = "research"  # Light research workflow conversations
    DEEP_RESEARCH_V2 = (
        "deep_research_v2"  # Premium deep research workflow conversations
    )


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
    pin_order: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class ConversationListItem(BaseModel):
    """Lightweight schema for conversation list"""

    id: uuid.UUID
    title: Optional[str]
    preview_text: Optional[str]
    is_pinned: bool
    pin_order: Optional[int] = None
    last_message_at: datetime
    message_count: int
    created_at: datetime
    conversation_type: ConversationType = ConversationType.MAIN
    status: Optional[str] = None
    metadata: Optional[dict] = None

    model_config = ConfigDict(from_attributes=True)


class ConversationListResponse(BaseModel):
    """Paginated conversation list response"""

    conversations: list[ConversationListItem]
    total: int
    page: int
    limit: int
    has_more: bool
    next_cursor: Optional[str] = None


class ConversationPinReorderRequest(BaseModel):
    """Request payload for pinned conversation reorder operations."""

    ordered_ids: list[uuid.UUID] = Field(
        ..., min_length=1, description="Pinned conversation IDs in desired order"
    )


class ConversationPinReorderResponse(BaseModel):
    """Response payload after applying pinned conversation order."""

    ordered_ids: list[uuid.UUID]
    updated_count: int


class ConversationBulkRequest(BaseModel):
    """Request payload for bulk conversation operations."""

    ids: list[uuid.UUID] = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Conversation IDs targeted by the bulk operation",
    )


class ConversationBulkDeleteResponse(BaseModel):
    """Response payload for bulk conversation deletion."""

    deleted_ids: list[uuid.UUID]
    deleted_count: int


class ConversationBulkExportRequest(ConversationBulkRequest):
    """Request payload for bulk export operations."""

    format: str = Field(
        "json", pattern="^(json|markdown)$", description="Export format for files"
    )
