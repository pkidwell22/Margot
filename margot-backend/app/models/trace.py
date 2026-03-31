"""
Pydantic models for trace events emitted over SSE during ReAct loop execution.

These models define the structure of real-time trace events that power
the interactive reasoning traces UI on desktop and iOS.

Ticket: MARGOT-TRACE-001
"""

from __future__ import annotations
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class TraceEventType(str, Enum):
    """All possible trace event subtypes."""
    STEP_START = "step_start"
    REASONING = "reasoning"
    TOOL_START = "tool_start"
    TOOL_PROGRESS = "tool_progress"
    TOOL_COMPLETE = "tool_complete"
    TOOL_ERROR = "tool_error"
    STEP_COMPLETE = "step_complete"
    SUBAGENT_START = "subagent_start"
    SUBAGENT_STEP = "subagent_step"
    SUBAGENT_COMPLETE = "subagent_complete"


class ToolCategory(str, Enum):
    """Tool categories for icon selection in the trace UI."""
    SEARCH = "search"
    FILE = "file"
    GITHUB = "github"
    ANALYTICS = "analytics"
    EMAIL = "email"
    DRIVE = "drive"
    BROWSER = "browser"
    CALENDAR = "calendar"
    SHEETS = "sheets"
    VOICE = "voice"
    IMAGE = "image"
    VIDEO = "video"
    CODING = "coding"
    RESEARCH = "research"
    TOOL = "tool"  # Default fallback


class ToolStatus(str, Enum):
    """Tool execution status."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"
    TIMEOUT = "timeout"


class OutputType(str, Enum):
    """Types of tool output for type-aware rendering."""
    JSON = "json"
    TEXT = "text"
    MARKDOWN = "markdown"
    DIFF = "diff"
    IMAGE = "image"
    ERROR = "error"


# --- Event Data Payloads ---

class StepStartData(BaseModel):
    step: int
    total_steps_estimate: Optional[int] = None


class ReasoningData(BaseModel):
    step: int
    text: str
    is_partial: bool = False


class ToolStartData(BaseModel):
    step: int
    call_id: str
    tool_name: str
    display_name: str
    category: ToolCategory = ToolCategory.TOOL
    input_summary: str
    input_full: Dict[str, Any] = Field(default_factory=dict)
    parallel_group: Optional[str] = None


class ToolProgressData(BaseModel):
    call_id: str
    tool_name: str
    progress_text: str
    progress_pct: Optional[float] = None  # 0.0 - 1.0


class ToolCompleteData(BaseModel):
    call_id: str
    tool_name: str
    display_name: str
    status: ToolStatus = ToolStatus.SUCCESS
    duration_ms: int
    output_summary: str
    output_full: Optional[Any] = None
    output_type: OutputType = OutputType.TEXT
    token_usage: Optional[Dict[str, int]] = None


class ToolErrorData(BaseModel):
    call_id: str
    tool_name: str
    display_name: str
    error: str
    error_type: str = "unknown"
    duration_ms: int
    recoverable: bool = False


class StepCompleteData(BaseModel):
    step: int
    has_more: bool = False


class SubagentStartData(BaseModel):
    agent_name: str
    display_name: str
    task_summary: str
    model: Optional[str] = None


class SubagentStepData(BaseModel):
    agent_name: str
    step: int
    tool_name: Optional[str] = None
    display_name: Optional[str] = None
    status: str = "running"
    summary: Optional[str] = None


class SubagentCompleteData(BaseModel):
    agent_name: str
    display_name: str
    status: str = "success"
    duration_ms: int
    summary: Optional[str] = None
    sources_count: Optional[int] = None
    facts_count: Optional[int] = None


# --- Main Trace Event ---

class TraceEvent(BaseModel):
    """
    Top-level trace event emitted over SSE.

    All trace events share this structure. The `event` field determines
    which data payload shape to expect in `data`.
    """
    type: Literal["trace"] = "trace"
    trace_id: str
    event: TraceEventType
    data: Dict[str, Any]
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
