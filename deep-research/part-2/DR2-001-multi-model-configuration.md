# DR2-001: Multi-Model Subagent Configuration

## Overview

Configure the four specialized research subagents with their respective LLM models via OpenRouter. This establishes the foundation for role-specific research with different model capabilities.

## Estimated Time: 1 hour

## Dependencies
- None (foundation ticket)

## Key Insight

Each subagent uses a different model optimized for its specific task:
- **Explorer** needs broad search and entity extraction → GLM-4.6
- **Analyst** needs reasoning and verification → Gemini 2.5 Flash Lite  
- **Synthesizer** needs pattern recognition → DeepSeek V3
- **Specialist** needs tool proficiency → MiniMax-M2

## Files to Create

### 1. `app/services/deep_research/config.py`

```python
"""
Deep Research Configuration

Model assignments and parameters for specialized subagents.
"""

from dataclasses import dataclass
from typing import Dict, Optional
from enum import Enum


class SubagentRole(Enum):
    """Subagent role types"""
    EXPLORER = "explorer"
    ANALYST = "analyst"
    SYNTHESIZER = "synthesizer"
    SPECIALIST = "specialist"


@dataclass
class SubagentConfig:
    """Configuration for a single subagent"""
    role: SubagentRole
    model: str
    display_name: str
    description: str
    temperature: float
    max_tokens: int
    max_iterations: int
    max_sources: int
    parallel_searches: int
    reasoning_enabled: bool = False  # For Gemini reasoning mode
    
    # Model-specific parameters
    extra_params: Optional[Dict] = None


# =============================================================================
# MODEL CONFIGURATION
# =============================================================================

SUBAGENT_CONFIGS: Dict[SubagentRole, SubagentConfig] = {
    SubagentRole.EXPLORER: SubagentConfig(
        role=SubagentRole.EXPLORER,
        model="zhipu-ai/glm-4.6",
        display_name="Explorer",
        description="Broad discovery and entity mapping",
        temperature=0.5,  # Slightly creative for diverse queries
        max_tokens=1500,
        max_iterations=4,
        max_sources=15,
        parallel_searches=4,
    ),
    
    SubagentRole.ANALYST: SubagentConfig(
        role=SubagentRole.ANALYST,
        model="google/gemini-2.5-flash-lite-preview-06-17",
        display_name="Analyst",
        description="Deep verification and credibility assessment",
        temperature=0.2,  # More deterministic for fact-checking
        max_tokens=1500,
        max_iterations=3,
        max_sources=12,
        parallel_searches=3,
        reasoning_enabled=True,  # Enable extended thinking
        extra_params={
            "reasoning": {
                "effort": "medium"  # low/medium/high
            }
        }
    ),
    
    SubagentRole.SYNTHESIZER: SubagentConfig(
        role=SubagentRole.SYNTHESIZER,
        model="deepseek/deepseek-chat-v3-0324",
        display_name="Synthesizer",
        description="Pattern recognition and contradiction detection",
        temperature=0.4,
        max_tokens=2000,
        max_iterations=3,
        max_sources=10,
        parallel_searches=3,
    ),
    
    SubagentRole.SPECIALIST: SubagentConfig(
        role=SubagentRole.SPECIALIST,
        model="minimax/minimax-m2",
        display_name="Specialist",
        description="Domain expertise and technical depth",
        temperature=0.3,
        max_tokens=1500,
        max_iterations=4,
        max_sources=12,
        parallel_searches=3,
    ),
}


# =============================================================================
# ORCHESTRATOR CONFIGURATION
# =============================================================================

ORCHESTRATOR_CONFIG = {
    "model": "x-ai/grok-4.1-fast",  # FREE tier
    "temperature": 0.3,
    "max_tokens": 4096,
    "context_window": 2_000_000,  # 2M tokens
}


# =============================================================================
# RESEARCH PARAMETERS
# =============================================================================

DEEP_RESEARCH_CONFIG = {
    # Timing targets
    "target_total_time_seconds": 120,  # 2 minutes target
    "subagent_timeout_seconds": 60,    # Max time per subagent
    "synthesis_timeout_seconds": 45,   # Max time for final synthesis
    
    # Quality targets
    "min_sources_per_subagent": 5,
    "max_sources_per_subagent": 15,
    "target_facts_total": 25,
    "citation_accuracy_target": 0.95,
    
    # Parallelization
    "run_subagents_parallel": True,
    "max_concurrent_searches": 4,
    
    # Output
    "include_knowledge_graph": True,
    "include_source_snippets": True,
    "max_report_sections": 6,
}


# =============================================================================
# MODEL PRICING (for cost tracking)
# =============================================================================

MODEL_PRICING = {
    # Model: (input_per_million, output_per_million)
    "x-ai/grok-4.1-fast": (0.0, 0.0),  # FREE
    "zhipu-ai/glm-4.6": (0.20, 0.60),
    "google/gemini-2.5-flash-lite-preview-06-17": (0.075, 0.30),
    "deepseek/deepseek-chat-v3-0324": (0.20, 0.80),
    "minimax/minimax-m2": (0.14, 2.49),
}


def get_subagent_config(role: SubagentRole) -> SubagentConfig:
    """Get configuration for a specific subagent role"""
    return SUBAGENT_CONFIGS[role]


def estimate_cost(
    model: str,
    input_tokens: int,
    output_tokens: int
) -> float:
    """Estimate cost for a model call"""
    if model not in MODEL_PRICING:
        return 0.0
    
    input_rate, output_rate = MODEL_PRICING[model]
    return (input_tokens * input_rate / 1_000_000) + (output_tokens * output_rate / 1_000_000)
```

### 2. `app/services/deep_research/model_client.py`

```python
"""
Multi-Model Client

Handles LLM calls for different subagent models via OpenRouter.
"""

import logging
from typing import Any, Dict, List, Optional, AsyncGenerator
from dataclasses import dataclass

from app.services.llm_service import LLMService
from app.services.deep_research.config import (
    SubagentConfig,
    SubagentRole,
    get_subagent_config,
    ORCHESTRATOR_CONFIG,
    estimate_cost
)

logger = logging.getLogger(__name__)


@dataclass
class ModelResponse:
    """Response from a model call"""
    content: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_estimate: float
    reasoning_content: Optional[str] = None  # For Gemini reasoning


class MultiModelClient:
    """
    Client for managing multiple LLM models for research subagents.
    
    Each subagent can use a different model optimized for its role.
    All calls go through OpenRouter.
    """
    
    def __init__(self, llm_service: LLMService):
        self.llm = llm_service
        self._cost_tracker: Dict[str, float] = {}
    
    async def call_subagent(
        self,
        role: SubagentRole,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict]] = None,
        tool_choice: Optional[str] = None,
    ) -> ModelResponse:
        """
        Make an LLM call for a specific subagent role.
        
        Args:
            role: The subagent role (determines which model to use)
            messages: Conversation messages
            tools: Optional tool definitions
            tool_choice: Optional tool choice constraint
        
        Returns:
            ModelResponse with content and metadata
        """
        config = get_subagent_config(role)
        
        logger.info(f"[MULTIMODEL] Calling {config.display_name} ({config.model})")
        
        # Build extra parameters
        extra_params = {}
        if config.reasoning_enabled and config.extra_params:
            extra_params = config.extra_params.copy()
        
        try:
            if tools:
                response = await self.llm.get_completion(
                    messages=messages,
                    model=config.model,
                    temperature=config.temperature,
                    max_tokens=config.max_tokens,
                    tools=tools,
                    tool_choice=tool_choice,
                    **extra_params
                )
            else:
                response = await self.llm.get_completion(
                    messages=messages,
                    model=config.model,
                    temperature=config.temperature,
                    max_tokens=config.max_tokens,
                    **extra_params
                )
            
            # Extract token usage
            usage = response.get("usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)
            
            # Calculate cost
            cost = estimate_cost(config.model, input_tokens, output_tokens)
            self._track_cost(config.model, cost)
            
            # Extract reasoning content if present (Gemini)
            reasoning_content = None
            if config.reasoning_enabled:
                reasoning_content = response.get("reasoning_content")
            
            logger.info(
                f"[MULTIMODEL] {config.display_name} complete: "
                f"{input_tokens} in / {output_tokens} out = ${cost:.4f}"
            )
            
            return ModelResponse(
                content=response.get("content", ""),
                model=config.model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_estimate=cost,
                reasoning_content=reasoning_content
            )
            
        except Exception as e:
            logger.error(f"[MULTIMODEL] {config.display_name} failed: {e}")
            raise
    
    async def call_orchestrator(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict]] = None,
        tool_choice: Optional[str] = None,
    ) -> ModelResponse:
        """
        Make an LLM call to the orchestrator (Grok 4.1 Fast).
        
        Used for:
        - Query analysis
        - Perspective discovery
        - Final synthesis
        - Report writing
        """
        config = ORCHESTRATOR_CONFIG
        
        logger.info(f"[MULTIMODEL] Calling Orchestrator ({config['model']})")
        
        try:
            if tools:
                response = await self.llm.get_completion(
                    messages=messages,
                    model=config["model"],
                    temperature=config["temperature"],
                    max_tokens=config["max_tokens"],
                    tools=tools,
                    tool_choice=tool_choice,
                )
            else:
                response = await self.llm.get_completion(
                    messages=messages,
                    model=config["model"],
                    temperature=config["temperature"],
                    max_tokens=config["max_tokens"],
                )
            
            usage = response.get("usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)
            
            # Grok is FREE
            cost = 0.0
            
            logger.info(
                f"[MULTIMODEL] Orchestrator complete: "
                f"{input_tokens} in / {output_tokens} out (FREE)"
            )
            
            return ModelResponse(
                content=response.get("content", ""),
                model=config["model"],
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_estimate=cost
            )
            
        except Exception as e:
            logger.error(f"[MULTIMODEL] Orchestrator failed: {e}")
            raise
    
    async def stream_orchestrator(
        self,
        messages: List[Dict[str, str]],
    ) -> AsyncGenerator[str, None]:
        """
        Stream response from orchestrator (for report writing).
        """
        config = ORCHESTRATOR_CONFIG
        
        async for chunk in self.llm.stream_completion(
            messages=messages,
            model=config["model"],
            temperature=config["temperature"],
            max_tokens=config["max_tokens"],
        ):
            yield chunk
    
    def _track_cost(self, model: str, cost: float):
        """Track cumulative cost per model"""
        if model not in self._cost_tracker:
            self._cost_tracker[model] = 0.0
        self._cost_tracker[model] += cost
    
    def get_total_cost(self) -> float:
        """Get total cost across all models"""
        return sum(self._cost_tracker.values())
    
    def get_cost_breakdown(self) -> Dict[str, float]:
        """Get cost breakdown by model"""
        return self._cost_tracker.copy()
    
    def reset_cost_tracker(self):
        """Reset cost tracking (call at start of new research session)"""
        self._cost_tracker = {}
```

## Environment Variables

Add to `.env`:

```bash
# Deep Research Models (via OpenRouter)
# All models use OPENROUTER_API_KEY

# Explorer: GLM-4.6 for broad discovery
DR_EXPLORER_MODEL=zhipu-ai/glm-4.6

# Analyst: Gemini 2.5 Flash Lite for verification
DR_ANALYST_MODEL=google/gemini-2.5-flash-lite-preview-06-17

# Synthesizer: DeepSeek V3 for pattern recognition
DR_SYNTHESIZER_MODEL=deepseek/deepseek-chat-v3-0324

# Specialist: MiniMax-M2 for domain expertise
DR_SPECIALIST_MODEL=minimax/minimax-m2

# Orchestrator: Grok 4.1 Fast (FREE)
DR_ORCHESTRATOR_MODEL=x-ai/grok-4.1-fast
```

## Testing

```python
"""Tests for multi-model configuration"""

import pytest
from app.services.deep_research.config import (
    SubagentRole,
    SubagentConfig,
    get_subagent_config,
    estimate_cost,
    SUBAGENT_CONFIGS,
    ORCHESTRATOR_CONFIG
)


class TestSubagentConfig:
    """Test subagent configuration"""
    
    def test_all_roles_configured(self):
        """Verify all roles have configurations"""
        for role in SubagentRole:
            config = get_subagent_config(role)
            assert config is not None
            assert config.model is not None
            assert config.temperature >= 0 and config.temperature <= 1
    
    def test_explorer_config(self):
        """Test Explorer specific config"""
        config = get_subagent_config(SubagentRole.EXPLORER)
        assert "glm" in config.model.lower()
        assert config.parallel_searches >= 3
        assert config.max_sources >= 10
    
    def test_analyst_has_reasoning(self):
        """Test Analyst has reasoning enabled"""
        config = get_subagent_config(SubagentRole.ANALYST)
        assert config.reasoning_enabled
        assert config.extra_params is not None
        assert "reasoning" in config.extra_params
    
    def test_orchestrator_is_free(self):
        """Test orchestrator uses free model"""
        model = ORCHESTRATOR_CONFIG["model"]
        assert "grok" in model.lower()


class TestCostEstimation:
    """Test cost estimation"""
    
    def test_grok_is_free(self):
        """Test Grok cost is zero"""
        cost = estimate_cost("x-ai/grok-4.1-fast", 10000, 1000)
        assert cost == 0.0
    
    def test_glm_cost(self):
        """Test GLM cost calculation"""
        # 1M input + 1M output = $0.20 + $0.60 = $0.80
        cost = estimate_cost("zhipu-ai/glm-4.6", 1_000_000, 1_000_000)
        assert cost == pytest.approx(0.80, rel=0.01)
    
    def test_typical_subagent_cost(self):
        """Test typical subagent call cost"""
        # 5K input + 1K output for GLM
        cost = estimate_cost("zhipu-ai/glm-4.6", 5000, 1000)
        assert cost < 0.01  # Should be under a penny
```

## Acceptance Criteria

- [ ] SubagentConfig dataclass defined with all required fields
- [ ] All four subagent roles configured with appropriate models
- [ ] Orchestrator configured to use Grok 4.1 Fast
- [ ] Cost estimation function implemented
- [ ] MultiModelClient can call different models
- [ ] Reasoning mode enabled for Gemini (Analyst)
- [ ] Cost tracking per model and total
- [ ] Environment variables documented
- [ ] All tests pass

## Notes

- GLM-4.6 ID may need verification on OpenRouter
- Gemini reasoning mode requires specific API parameters
- MiniMax-M2 has higher output cost - keep responses focused
- All models accessed through single OPENROUTER_API_KEY
- Consider adding fallback models if primary fails
