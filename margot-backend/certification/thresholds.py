"""Tier threshold constants from CERTIFICATION_MATRIX_SPEC (AGNOSTIC-401)."""

CERTIFIED = {
    "tool_success_rate": 0.95,
    "tool_choice_obedience_rate": 0.95,
    "malformed_recovery_rate": 0.90,
    "json_validity_rate": 0.98,
    "memory_parse_rate": 0.99,
    "hallucinated_results_max": 0,
    "trace_completeness_rate": 1.0,
    "streamed_assembly_rate": 0.99,
    "fallback_rate_max": 0.05,
    "overhead_p95_ms_max": 40,
    "latency_regression_max_pct": 0.25,
}

FALLBACK_ASSISTED = {
    "tool_success_rate": 0.80,
    "hallucinated_results_max": 0,
    "trace_completeness_rate": 1.0,
    "tool_failure_rate_max": 0.25,
    "overhead_p95_ms_max": 40,
}

# Hard fail conditions — immediate disqualification from both tiers
HARD_FAIL_TESTS = {"C018", "C004", "C015", "C013"}

# All candidate model IDs (from profiles.py, excluding Grok baseline)
CANDIDATE_MODEL_IDS = [
    "openai/gpt-5.4",
    "anthropic/claude-sonnet-4.6",
    "google/gemini-3.1-pro-preview-customtools",
    "z-ai/glm-5",
    "minimax/minimax-m2.5",
    "moonshotai/kimi-k2.5",
]

BASELINE_MODEL_ID = "x-ai/grok-4.1-fast"

# Cost estimate per API call (rough average across models)
ESTIMATED_COST_PER_CALL_USD = 0.035
