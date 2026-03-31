"""Model-agnostic coordinator runtime types (AGNOSTIC-101).

Defines the core dataclasses for model profiles, runtime configuration,
and normalized LLM request/response shapes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


# --- Tier and capability type aliases ---

Tier = Literal["certified", "fallback", "experimental", "unsupported"]
ReasoningMode = Literal["none", "openrouter_reasoning"]
ReasoningLevel = Literal["default", "none", "minimal", "low", "medium", "high", "xhigh"]
Reliability = Literal["high", "medium", "low", "untested"]
LatencyClass = Literal["fast", "balanced", "slow"]
CostClass = Literal["low", "medium", "high"]
FallbackMode = Literal["off", "safe", "aggressive"]
ScheduledTaskPolicy = Literal["default_certified", "selected_if_certified"]


@dataclass(frozen=True)
class ModelProfile:
    """Immutable capability profile for an OpenRouter coordinator model.

    Capability booleans are sourced from provider docs / OpenRouter metadata
    unless validated by the certification harness (Phase 4).
    """

    model_id: str
    display_name: str
    provider: str
    family: str
    tier: Tier

    # Capability flags (wiring-level: needed for adapter request building)
    supports_streaming: bool
    supports_tool_calls: bool
    supports_parallel_tool_calls: bool
    supports_structured_output: bool
    supports_reasoning_toggle: bool
    supports_stream_usage: bool
    supports_prompt_caching: bool

    # Reasoning translation
    reasoning_mode: ReasoningMode

    # Quality classifiers (coarse: set conservatively, refined by certification)
    tool_call_reliability: Reliability
    json_reliability: Reliability
    latency_class: LatencyClass
    cost_class: CostClass

    # Runtime gating
    supports_reasoning_levels: bool = False
    reasoning_required: bool = False  # Reasoning cannot be disabled for this endpoint
    allowed_runtimes: frozenset[str] = frozenset({"chat"})


@dataclass
class CoordinatorRuntimeConfig:
    """Per-turn runtime configuration resolved from profile + request.

    Phase 1 invariants: allow_fallbacks=False, fallback_mode="off".
    """

    requested_model: str
    selected_profile: ModelProfile
    effective_chat_model: str
    effective_memory_extraction_model: str
    reasoning_enabled: bool
    allow_fallbacks: bool
    fallback_mode: FallbackMode = "off"
    reasoning_level: ReasoningLevel = "default"
    fallback_target_model: str | None = None
    scheduled_task_policy: ScheduledTaskPolicy = "default_certified"
    runtime_flags: dict[str, Any] = field(default_factory=dict)


@dataclass
class NormalizedLLMChunk:
    """Single normalized chunk from a streaming LLM response."""

    content_delta: str | None = None
    tool_call_deltas: list[dict] = field(default_factory=list)
    finish_reason: str | None = None
    usage: dict[str, Any] | None = None
    provider_metadata: dict[str, Any] | None = None
    reasoning_text: str | None = None
    reasoning_details: list[dict] | None = None
    reasoning_opaque: str | None = None


@dataclass
class NormalizedLLMResult:
    """Complete non-streaming LLM response."""

    content: str | None = None
    tool_calls: list[dict] = field(default_factory=list)
    finish_reason: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    provider_metadata: dict[str, Any] = field(default_factory=dict)
    reasoning_text: str | None = None
    reasoning_details: list[dict] | None = None
    reasoning_opaque: str | None = None
