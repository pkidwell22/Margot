"""Pydantic models for coding task execution and reasoning preservation."""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Literal
from uuid import UUID
from datetime import datetime


class CodingTaskRequest(BaseModel):
    """Request model for coding task execution."""

    task: str = Field(..., min_length=10, description="High-level coding task description")
    user_id: str = Field(..., description="User identifier")
    context: Optional[Dict[str, Any]] = Field(
        default_factory=dict,
        description="Additional context (file paths, requirements, etc.)"
    )
    max_iterations: int = Field(
        default=20,
        ge=1,
        le=30,
        description="Max ReAct loop iterations"
    )
    include_tests: bool = Field(
        default=True,
        description="Whether to generate tests"
    )
    language: Optional[str] = Field(None, description="Target programming language")
    framework: Optional[str] = Field(None, description="Target framework")


class ReasoningDetail(BaseModel):
    """
    Reasoning detail from OpenRouter response.

    Critical for MiniMax-M2: Must preserve these blocks in conversation
    history to maintain reasoning continuity during tool calling.
    """

    type: Literal[
        "reasoning.summary",
        "reasoning.encrypted",
        "reasoning.text"
    ]
    format: str  # "anthropic-claude-v1", "openai-responses-v1", etc.
    text: Optional[str] = None  # For reasoning.text type
    content: Optional[str] = None  # For encrypted type
    summary: Optional[str] = None  # For summary type
    index: Optional[int] = None
    signature: Optional[str] = None


class AssistantMessage(BaseModel):
    """
    Assistant message with reasoning preservation.

    When MiniMax-M2 returns reasoning_details, they MUST be preserved
    in the conversation history for tool calling continuity.
    """

    role: Literal["assistant"] = "assistant"
    content: str
    reasoning_details: Optional[List[ReasoningDetail]] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None


class ToolResultMessage(BaseModel):
    """Tool result message for conversation history."""

    role: Literal["tool"] = "tool"
    content: str
    tool_call_id: str


class CodingTaskResponse(BaseModel):
    """Response model for coding task execution."""

    task_id: UUID
    status: Literal["completed", "failed", "partial"]
    iterations: int
    files_modified: List[str]
    files_created: List[str]
    tests_generated: List[str]
    summary: str
    reasoning_trace: List[str]  # Human-readable reasoning steps
    practices_used: List[UUID]  # Practice IDs from RAG
    execution_time_ms: int
    token_usage: Dict[str, int]
    error: Optional[str] = None


class CodingTaskStatus(BaseModel):
    """Status update during task execution (for SSE streaming)."""

    task_id: UUID
    status: str
    current_iteration: int
    last_action: str
    timestamp: datetime
