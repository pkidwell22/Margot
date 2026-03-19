"""Presentation layer: ModelProfile → API response mapping (Phase 3).

Pure functions that transform internal ModelProfile dataclasses into
the catalog API response shapes defined in the plan.
"""

from __future__ import annotations

from .types import ModelProfile


# --- Static display metadata (not on the dataclass) ---

DISPLAY_METADATA: dict[str, dict[str, str]] = {
    "x-ai/grok-4.1-fast": {
        "subtitle": "Production coordinator — fast, reliable, certified",
        "description": (
            "Grok 4.1 Fast is the production-proven coordinator model with "
            "full tool-calling support, parallel execution, prompt caching, "
            "and reasoning levels. Certified for all runtimes."
        ),
    },
    "openai/gpt-5.4": {
        "subtitle": "OpenAI flagship — high capability, higher cost",
        "description": (
            "GPT-5.4 offers strong tool-calling and structured output support. "
            "Fallback-assisted tier (15/18 certification)."
        ),
    },
    "anthropic/claude-sonnet-4.6": {
        "subtitle": "Anthropic — certified, balanced capability and cost",
        "description": (
            "Claude Sonnet 4.6 provides reliable tool calling and structured output. "
            "Certified coordinator (17/18 certification)."
        ),
    },
    "google/gemini-3.1-pro-preview-customtools": {
        "subtitle": "Google custom-tools — certified, balanced latency",
        "description": (
            "Gemini 3.1 Pro with custom tool support. "
            "Certified coordinator (17/18 certification)."
        ),
    },
    "z-ai/glm-5": {
        "subtitle": "Zhipu GLM-5 — low cost, fallback-assisted",
        "description": (
            "GLM-5 from Zhipu AI. Fallback-assisted tier "
            "(16/18 certification)."
        ),
    },
    "minimax/minimax-m2.5": {
        "subtitle": "Minimax M2.5 — low cost, fallback-assisted",
        "description": (
            "Minimax M2.5. Fallback-assisted tier "
            "(16/18 certification, low JSON reliability)."
        ),
    },
    "minimax/minimax-m2.7": {
        "subtitle": "Minimax M2.7 — low cost, structured output",
        "description": (
            "Minimax M2.7 with 205k context. "
            "Fallback-assisted tier, not yet certified."
        ),
    },
    "moonshotai/kimi-k2.5": {
        "subtitle": "Moonshot Kimi K2.5 — perfect scores, high latency",
        "description": (
            "Kimi K2.5 from Moonshot AI. 18/18 certification "
            "but ~10x slower than Grok. Fallback-assisted due to latency."
        ),
    },
    "xiaomi/mimo-v2-pro": {
        "subtitle": "Xiaomi MiMo V2 Pro — reasoning model, low cost",
        "description": (
            "MiMo V2 Pro from Xiaomi. "
            "Reasoning-focused, fallback-assisted tier."
        ),
    },
    "xiaomi/mimo-v2-omni": {
        "subtitle": "Xiaomi MiMo V2 Omni — multimodal, low cost",
        "description": (
            "MiMo V2 Omni from Xiaomi. "
            "Multimodal capabilities, fallback-assisted tier."
        ),
    },
}


def _map_tier(internal_tier: str) -> str:
    """Map internal tier to API-facing tier label."""
    if internal_tier == "fallback":
        return "fallback-assisted"
    return internal_tier


def _compute_badges(profile: ModelProfile) -> list[str]:
    """Compute display badges from profile capabilities."""
    badges: list[str] = []
    if profile.tier == "certified":
        badges.append("Certified")
    elif profile.tier == "experimental":
        badges.append("Experimental")
    if profile.supports_reasoning_toggle:
        badges.append("Reasoning")
    return badges


def _compute_warnings(profile: ModelProfile) -> list[str]:
    """Compute warning messages from profile."""
    warnings: list[str] = []
    if profile.tier == "experimental":
        warnings.append("This model has not been certified for coordinator use.")
    if "scheduled_task" not in profile.allowed_runtimes:
        warnings.append("Scheduled tasks are disabled for this model.")
    return warnings


def _compute_recommended_for(profile: ModelProfile) -> list[str]:
    """Compute recommended use-cases from capabilities."""
    recs: list[str] = []
    if profile.supports_parallel_tool_calls:
        recs.append("tool-heavy")
    if profile.supports_reasoning_toggle:
        recs.append("reasoning")
    if profile.cost_class == "low":
        recs.append("cost-sensitive")
    if profile.latency_class == "fast":
        recs.append("low-latency")
    return recs


def profile_to_catalog_entry(
    profile: ModelProfile, default_model_id: str
) -> dict:
    """Map a ModelProfile to the list-level catalog entry shape."""
    meta = DISPLAY_METADATA.get(profile.model_id, {})
    return {
        "id": profile.model_id,
        "display_name": profile.display_name,
        "subtitle": meta.get("subtitle", ""),
        "provider": profile.provider,
        "tier": _map_tier(profile.tier),
        "badges": _compute_badges(profile),
        "warnings": _compute_warnings(profile),
        "latency_class": profile.latency_class,
        "cost_class": profile.cost_class,
        "is_default": profile.model_id == default_model_id,
        "selection_policy": {
            "allowed": True,
            "requires_confirmation": profile.tier == "experimental",
        },
        "recommended_for": _compute_recommended_for(profile),
        "reasoning": {
            "supported": profile.supports_reasoning_toggle,
            "levels_supported": profile.supports_reasoning_levels,
        },
    }


def profile_to_detail_entry(
    profile: ModelProfile, default_model_id: str
) -> dict:
    """Map a ModelProfile to the detail-level entry with capabilities and runtime_policy."""
    entry = profile_to_catalog_entry(profile, default_model_id)
    meta = DISPLAY_METADATA.get(profile.model_id, {})

    entry["description"] = meta.get("description", "")
    entry["family"] = profile.family
    entry["capabilities"] = {
        "streaming": profile.supports_streaming,
        "tool_calls": profile.supports_tool_calls,
        "parallel_tool_calls": profile.supports_parallel_tool_calls,
        "structured_output": profile.supports_structured_output,
        "reasoning_toggle": profile.supports_reasoning_toggle,
        "stream_usage": profile.supports_stream_usage,
        "prompt_caching": profile.supports_prompt_caching,
    }
    entry["runtime_policy"] = {
        "allowed_runtimes": sorted(profile.allowed_runtimes),
        "reasoning_mode": profile.reasoning_mode,
        "tool_call_reliability": profile.tool_call_reliability,
        "json_reliability": profile.json_reliability,
    }
    return entry
