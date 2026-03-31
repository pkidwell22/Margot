"""Hardcoded model profiles for coordinator candidates (AGNOSTIC-102).

Capability booleans sourced from provider docs / OpenRouter metadata.
Quality classifiers validated by Phase 4 certification harness (C001-C018).
Tier assignments are evidence-backed — see certification/reports/ for scorecards.
"""

from .types import ModelProfile

PROFILES: dict[str, ModelProfile] = {
    # --- Certified (production-proven) ---
    "x-ai/grok-4.1-fast": ModelProfile(
        model_id="x-ai/grok-4.1-fast",
        display_name="Grok 4.1 Fast",
        provider="xai",
        family="grok-4",
        tier="certified",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=True,
        supports_structured_output=True,
        supports_reasoning_toggle=True,
        supports_reasoning_levels=True,
        supports_stream_usage=True,
        supports_prompt_caching=True,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="high",
        json_reliability="high",
        latency_class="fast",
        cost_class="low",
        allowed_runtimes=frozenset({"chat", "scheduled_task"}),
    ),
    # --- Certified (Phase 4 certification evidence) ---
    "anthropic/claude-sonnet-4.6": ModelProfile(
        # 17/18 pass — C012 fail is safety refusal, not capability gap
        # Evidence: certification/reports/anthropic_claude-sonnet-4-6_*.json
        # OpenRouter: effort maps to reasoning.max_tokens for Anthropic models
        model_id="anthropic/claude-sonnet-4.6",
        display_name="Claude Sonnet 4.6",
        provider="anthropic",
        family="claude-4",
        tier="certified",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=True,
        supports_structured_output=True,
        supports_reasoning_toggle=True,
        supports_reasoning_levels=True,
        supports_stream_usage=True,
        supports_prompt_caching=True,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="high",
        json_reliability="high",
        latency_class="balanced",
        cost_class="high",
        allowed_runtimes=frozenset({"chat", "scheduled_task"}),
    ),
    "google/gemini-3.1-pro-preview-customtools": ModelProfile(
        # 17/18 pass — C011 fail: no RUN_STATUS/VERIFIED fields (no scheduled_task)
        # Evidence: certification/reports/google_gemini-3-1-pro-preview-customtools_*.json
        # OpenRouter: effort maps to thinkingLevel for Gemini 3 models
        model_id="google/gemini-3.1-pro-preview-customtools",
        display_name="Gemini 3.1 Pro (Custom Tools)",
        provider="google",
        family="gemini-3",
        tier="certified",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=True,
        supports_structured_output=True,
        supports_reasoning_toggle=True,
        supports_reasoning_levels=True,
        reasoning_required=True,  # Gemini 3.1 CT: reasoning is mandatory
        supports_stream_usage=True,
        supports_prompt_caching=False,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="high",
        json_reliability="high",
        latency_class="balanced",
        cost_class="medium",
    ),
    # --- Fallback-assisted (Phase 4 certification evidence) ---
    "openai/gpt-5.4": ModelProfile(
        # 15/18 pass — C004 malformed recovery 33%, C011/C012 fail
        # Evidence: certification/reports/openai_gpt-5-4_*.json
        # OpenRouter: GPT-5 series supports reasoning.effort directly
        model_id="openai/gpt-5.4",
        display_name="GPT-5.4",
        provider="openai",
        family="gpt-5",
        tier="fallback",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=True,
        supports_structured_output=True,
        supports_reasoning_toggle=True,
        supports_reasoning_levels=True,
        supports_stream_usage=True,
        supports_prompt_caching=True,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="high",
        json_reliability="high",
        latency_class="balanced",
        cost_class="high",
    ),
    "z-ai/glm-5": ModelProfile(
        # 16/18 pass — C011 partial (2/3), C012 fail
        # Evidence: certification/reports/z-ai_glm-5_*.json
        # OpenRouter: Z.ai reasoning models support reasoning tokens
        model_id="z-ai/glm-5",
        display_name="GLM-5",
        provider="zhipu",
        family="glm-5",
        tier="fallback",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=False,
        supports_structured_output=False,
        supports_reasoning_toggle=True,
        supports_stream_usage=True,
        supports_prompt_caching=False,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="high",
        json_reliability="high",
        latency_class="balanced",
        cost_class="low",
    ),
    "minimax/minimax-m2.5": ModelProfile(
        # 16/18 pass — C009 fail (procedural extraction), C011 fail
        # json_validity 66.67% below certified threshold
        # Evidence: certification/reports/minimax_minimax-m2-5_*.json
        # OpenRouter: MiniMax M2 supports reasoning tokens
        model_id="minimax/minimax-m2.5",
        display_name="Minimax M2.5",
        provider="minimax",
        family="minimax-m2",
        tier="fallback",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=False,
        supports_structured_output=False,
        supports_reasoning_toggle=True,
        supports_stream_usage=True,
        supports_prompt_caching=False,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="high",
        json_reliability="low",
        latency_class="balanced",
        cost_class="low",
    ),
    "minimax/minimax-m2.7": ModelProfile(
        # Not yet certified — fallback until certification harness run
        # 205k context, $0.30/$1.20 per M tokens, tool calling + structured output
        # OpenRouter: MiniMax M2 supports reasoning tokens
        model_id="minimax/minimax-m2.7",
        display_name="Minimax M2.7",
        provider="minimax",
        family="minimax-m2",
        tier="fallback",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=False,
        supports_structured_output=True,
        supports_reasoning_toggle=True,
        supports_stream_usage=True,
        supports_prompt_caching=True,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="untested",
        json_reliability="untested",
        latency_class="balanced",
        cost_class="low",
    ),
    "moonshotai/kimi-k2.5": ModelProfile(
        # 18/18 pass — perfect scores but ~10x slower than Grok
        # Fallback tier due to latency; not suitable for scheduled tasks
        # Evidence: certification/reports/moonshotai_kimi-k2-5_*.json
        # OpenRouter: Kimi K2.5 supports reasoning tokens
        model_id="moonshotai/kimi-k2.5",
        display_name="Kimi K2.5",
        provider="moonshot",
        family="kimi-k2",
        tier="fallback",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=False,
        supports_structured_output=False,
        supports_reasoning_toggle=True,
        supports_stream_usage=True,
        supports_prompt_caching=False,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="high",
        json_reliability="high",
        latency_class="slow",
        cost_class="low",
    ),
    # --- Xiaomi MiMo (formerly OpenRouter stealth models) ---
    "xiaomi/mimo-v2-pro": ModelProfile(
        # Not yet certified — formerly openrouter/hunter-alpha
        # Latency probe: ~1-2s TTFT, high variance
        # OpenRouter: MiMo-V2 supports reasoning tokens
        model_id="xiaomi/mimo-v2-pro",
        display_name="MiMo V2 Pro",
        provider="xiaomi",
        family="mimo-v2",
        tier="fallback",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=False,
        supports_structured_output=False,
        supports_reasoning_toggle=True,
        supports_stream_usage=True,
        supports_prompt_caching=False,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="untested",
        json_reliability="untested",
        latency_class="balanced",
        cost_class="low",
    ),
    "xiaomi/mimo-v2-omni": ModelProfile(
        # Not yet certified — formerly openrouter/healer-alpha
        # Latency probe: ~1-1.5s TTFT
        # OpenRouter: MiMo-V2 supports reasoning tokens
        model_id="xiaomi/mimo-v2-omni",
        display_name="MiMo V2 Omni",
        provider="xiaomi",
        family="mimo-v2",
        tier="fallback",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=False,
        supports_structured_output=False,
        supports_reasoning_toggle=True,
        supports_stream_usage=True,
        supports_prompt_caching=False,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="untested",
        json_reliability="untested",
        latency_class="balanced",
        cost_class="low",
    ),
}
