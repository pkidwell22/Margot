"""
Multi-Model Client for Deep Research

Handles LLM calls for different subagent models via OpenRouter.
Each subagent uses a model optimized for its specific role.
"""

import logging
from typing import Any, Dict, List, Optional, AsyncGenerator
from dataclasses import dataclass

from app.services.llm_service import get_llm_service
from app.services.light_research.config import (
    SubagentConfig,
    SUBAGENT_CONFIGS,
    ORCHESTRATOR_MODEL,
    SYNTHESIS_MODEL,
)

logger = logging.getLogger(__name__)


# Model pricing per million tokens (input, output)
MODEL_PRICING = {
    "x-ai/grok-4.1-fast": (0.30, 0.60),  # Grok 4.1 Fast
    "zhipu-ai/glm-4.6": (0.20, 0.60),
    "google/gemini-2.5-flash-preview-05-20": (0.075, 0.30),
    "deepseek/deepseek-chat-v3-0324": (0.20, 0.80),
    "minimax/minimax-m2": (0.14, 2.49),
}


@dataclass
class ModelResponse:
    """Response from a model call"""
    content: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_estimate: float
    tool_calls: Optional[List[Any]] = None
    reasoning_content: Optional[str] = None


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate cost for a model call"""
    if model not in MODEL_PRICING:
        return 0.0

    input_rate, output_rate = MODEL_PRICING[model]
    return (input_tokens * input_rate / 1_000_000) + (output_tokens * output_rate / 1_000_000)


class MultiModelClient:
    """
    Client for managing multiple LLM models for research subagents.

    Each subagent uses a different model optimized for its role:
    - Explorer (GLM-4.6): Broad discovery, fast
    - Analyst (Gemini 2.5 Flash): Verification, reasoning
    - Synthesizer (DeepSeek V3): Pattern recognition
    - Specialist (MiniMax-M2): Domain expertise
    - Orchestrator (Grok 4.1 Fast): FREE coordination
    """

    def __init__(self):
        self.llm = get_llm_service()
        self._cost_tracker: Dict[str, float] = {}
        self._token_tracker: Dict[str, Dict[str, int]] = {}

    async def call_subagent(
        self,
        agent_type: str,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict]] = None,
        tool_choice: Optional[str] = None,
    ) -> ModelResponse:
        """
        Make an LLM call for a specific subagent.

        Args:
            agent_type: The subagent type (explorer, analyst, synthesizer, specialist)
            messages: Conversation messages
            tools: Optional tool definitions
            tool_choice: Optional tool choice constraint

        Returns:
            ModelResponse with content and metadata
        """
        config = SUBAGENT_CONFIGS.get(agent_type)
        if not config:
            raise ValueError(f"Unknown agent type: {agent_type}")

        logger.info(f"[MULTIMODEL] Calling {agent_type.upper()} ({config.model})")

        try:
            response = await self.llm.get_completion(
                messages=messages,
                model=config.model,
                temperature=config.temperature,
                max_tokens=4096,
                tools=tools,
                tool_choice=tool_choice,
            )

            # Extract token usage
            usage = response.get("usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)

            # Calculate cost
            cost = estimate_cost(config.model, input_tokens, output_tokens)
            self._track_usage(config.model, input_tokens, output_tokens, cost)

            logger.info(
                f"[MULTIMODEL] {agent_type.upper()} complete: "
                f"{input_tokens} in / {output_tokens} out = ${cost:.4f}"
            )

            return ModelResponse(
                content=response.get("content", ""),
                model=config.model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_estimate=cost,
                tool_calls=response.get("tool_calls"),
            )

        except Exception as e:
            logger.error(f"[MULTIMODEL] {agent_type.upper()} failed: {e}")
            raise

    async def call_orchestrator(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict]] = None,
        tool_choice: Optional[str] = None,
        max_tokens: int = 4096,
    ) -> ModelResponse:
        """
        Make an LLM call to the orchestrator (Grok 4.1 Fast - FREE).

        Used for:
        - Query analysis
        - Research planning
        - Final synthesis
        - Report writing
        """
        logger.info(f"[MULTIMODEL] Calling Orchestrator ({ORCHESTRATOR_MODEL})")

        try:
            response = await self.llm.get_completion(
                messages=messages,
                model=ORCHESTRATOR_MODEL,
                temperature=0.3,
                max_tokens=max_tokens,
                tools=tools,
                tool_choice=tool_choice,
            )

            usage = response.get("usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)

            # Grok is FREE
            self._track_usage(ORCHESTRATOR_MODEL, input_tokens, output_tokens, 0.0)

            logger.info(
                f"[MULTIMODEL] Orchestrator complete: "
                f"{input_tokens} in / {output_tokens} out (FREE)"
            )

            return ModelResponse(
                content=response.get("content", ""),
                model=ORCHESTRATOR_MODEL,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_estimate=0.0,
                tool_calls=response.get("tool_calls"),
            )

        except Exception as e:
            logger.error(f"[MULTIMODEL] Orchestrator failed: {e}")
            raise

    async def stream_orchestrator(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int = 8192,
    ) -> AsyncGenerator[str, None]:
        """
        Stream response from orchestrator (for report writing).
        """
        async for chunk in self.llm.stream_completion(
            messages=messages,
            model=ORCHESTRATOR_MODEL,
            temperature=0.3,
            max_tokens=max_tokens,
        ):
            yield chunk

    async def call_synthesis(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int = 8192,
    ) -> ModelResponse:
        """
        Make an LLM call for final synthesis (Grok 4.1 Fast - FREE).

        Used for combining all subagent outputs into final report.
        """
        logger.info(f"[MULTIMODEL] Calling Synthesis ({SYNTHESIS_MODEL})")

        try:
            response = await self.llm.get_completion(
                messages=messages,
                model=SYNTHESIS_MODEL,
                temperature=0.3,
                max_tokens=max_tokens,
            )

            usage = response.get("usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)

            self._track_usage(SYNTHESIS_MODEL, input_tokens, output_tokens, 0.0)

            logger.info(
                f"[MULTIMODEL] Synthesis complete: "
                f"{input_tokens} in / {output_tokens} out (FREE)"
            )

            return ModelResponse(
                content=response.get("content", ""),
                model=SYNTHESIS_MODEL,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_estimate=0.0,
            )

        except Exception as e:
            logger.error(f"[MULTIMODEL] Synthesis failed: {e}")
            raise

    def _track_usage(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cost: float
    ):
        """Track token usage and cost per model"""
        if model not in self._cost_tracker:
            self._cost_tracker[model] = 0.0
            self._token_tracker[model] = {"input": 0, "output": 0}

        self._cost_tracker[model] += cost
        self._token_tracker[model]["input"] += input_tokens
        self._token_tracker[model]["output"] += output_tokens

    def get_total_cost(self) -> float:
        """Get total cost across all models"""
        return sum(self._cost_tracker.values())

    def get_cost_breakdown(self) -> Dict[str, float]:
        """Get cost breakdown by model"""
        return self._cost_tracker.copy()

    def get_token_breakdown(self) -> Dict[str, Dict[str, int]]:
        """Get token usage breakdown by model"""
        return self._token_tracker.copy()

    def get_usage_summary(self) -> Dict[str, Any]:
        """Get complete usage summary"""
        return {
            "total_cost": self.get_total_cost(),
            "cost_by_model": self.get_cost_breakdown(),
            "tokens_by_model": self.get_token_breakdown(),
        }

    def reset_tracking(self):
        """Reset usage tracking (call at start of new research session)"""
        self._cost_tracker = {}
        self._token_tracker = {}


# Singleton instance
_client: Optional[MultiModelClient] = None


def get_multi_model_client() -> MultiModelClient:
    """Get or create the shared MultiModelClient instance"""
    global _client
    if _client is None:
        _client = MultiModelClient()
    return _client
