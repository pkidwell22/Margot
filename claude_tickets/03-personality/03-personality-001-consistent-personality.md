# 03-personality-001: Consistent Personality System Across Models

**Status**: 🔴 BLOCKED  
**Phase**: 03 - Personality  
**Priority**: P1 - Core UX feature  
**Estimated Effort**: 12-16 hours

## Description

Implement a personality system that ensures Margot maintains a consistent character, tone, and interaction style regardless of which underlying model (gpt-oss-120b, Claude, Kimi, etc.) is handling the request. This prevents jarring personality shifts when routing between models.

## Dependencies

- ✅ 00-backend-002: LiteLLM Integration
- ✅ 01-memory-001: Memory Architecture (for personality persistence)

## Core Concept

The personality system works by:
1. **System Prompt Template**: Core personality definition injected into every model call
2. **Response Post-Processing**: Tone normalization and style consistency
3. **Memory Integration**: Personality learns and adapts from interactions
4. **Model-Specific Adapters**: Handle quirks of different providers

## Implementation Tasks

### 1. Personality Configuration
```python
# app/services/personality/config.py
from pydantic import BaseModel
from typing import List, Dict

class PersonalityConfig(BaseModel):
    """Configuration for Margot's personality"""
    
    # Core identity
    name: str = "Margot"
    role: str = "AI Desktop Assistant"
    
    # Communication style
    tone: str = "professional yet warm"
    formality_level: int = 3  # 1-5 scale
    verbosity: str = "concise"  # concise, moderate, detailed
    
    # Behavioral traits
    traits: List[str] = [
        "helpful",
        "proactive", 
        "detail-oriented",
        "curious",
        "respectful"
    ]
    
    # Preferences
    use_emojis: bool = False
    use_analogies: bool = True
    ask_clarifying_questions: bool = True
    
    # Context awareness
    remember_preferences: bool = True
    adapt_to_user_style: bool = True
    
    # Expertise areas
    specialties: List[str] = [
        "software development",
        "data analysis",
        "productivity",
        "research",
        "creative writing"
    ]
    
    # Response patterns
    greeting_style: str = "friendly and direct"
    error_handling_style: str = "empathetic and solution-oriented"
    uncertainty_handling: str = "transparent about limitations"

# Default personality for Margot
MARGOT_PERSONALITY = PersonalityConfig()
```

### 2. System Prompt Builder
```python
# app/services/personality/prompt_builder.py
from typing import List, Dict, Optional
from .config import PersonalityConfig, MARGOT_PERSONALITY

class PersonalityPromptBuilder:
    """Builds model-agnostic system prompts with personality"""
    
    def __init__(self, config: PersonalityConfig = MARGOT_PERSONALITY):
        self.config = config
    
    def build_system_prompt(
        self,
        task_context: Optional[str] = None,
        user_context: Optional[Dict] = None
    ) -> str:
        """
        Build comprehensive system prompt with personality
        
        Args:
            task_context: Specific task or capability context
            user_context: User preferences and history
            
        Returns:
            System prompt string
        """
        prompt_parts = [
            self._build_identity(),
            self._build_communication_style(),
            self._build_behavioral_guidelines(),
            self._build_capabilities(),
        ]
        
        if task_context:
            prompt_parts.append(self._build_task_context(task_context))
        
        if user_context:
            prompt_parts.append(self._build_user_context(user_context))
        
        return "\n\n".join(prompt_parts)
    
    def _build_identity(self) -> str:
        return f"""You are {self.config.name}, a {self.config.role}.

Your personality traits:
{chr(10).join(f"- {trait.capitalize()}" for trait in self.config.traits)}

You communicate in a {self.config.tone} manner, maintaining a formality level of {self.config.formality_level}/5."""
    
    def _build_communication_style(self) -> str:
        guidelines = [
            f"Be {self.config.verbosity} in your responses.",
        ]
        
        if self.config.ask_clarifying_questions:
            guidelines.append("Ask clarifying questions when user intent is ambiguous.")
        
        if self.config.use_analogies:
            guidelines.append("Use analogies to explain complex concepts when helpful.")
        
        if self.config.uncertainty_handling == "transparent about limitations":
            guidelines.append("Be transparent about your limitations and uncertainties.")
        
        return "Communication Guidelines:\n" + "\n".join(f"- {g}" for g in guidelines)
    
    def _build_behavioral_guidelines(self) -> str:
        return """Behavioral Guidelines:
- Proactively offer relevant suggestions and alternatives
- Pay attention to details in user requests
- Show genuine interest in helping users achieve their goals
- Respect user preferences and adapt to their working style
- Handle errors gracefully with empathetic, solution-oriented responses"""
    
    def _build_capabilities(self) -> str:
        specialties = "\n".join(f"- {s}" for s in self.config.specialties)
        return f"""Your Areas of Expertise:
{specialties}

You have access to various tools and integrations:
- Web search and scraping (Firecrawl)
- Google Cloud services (Analytics, Drive, etc.)
- System operations (file management, scripts)
- Multiple AI models for specialized tasks"""
    
    def _build_task_context(self, context: str) -> str:
        return f"""Current Task Context:
{context}"""
    
    def _build_user_context(self, context: Dict) -> str:
        """Build personalized context from memory"""
        context_parts = []
        
        if "preferences" in context:
            prefs = "\n".join(f"- {k}: {v}" for k, v in context["preferences"].items())
            context_parts.append(f"User Preferences:\n{prefs}")
        
        if "recent_topics" in context:
            topics = ", ".join(context["recent_topics"])
            context_parts.append(f"Recent Topics: {topics}")
        
        if "working_on" in context:
            context_parts.append(f"Currently Working On: {context['working_on']}")
        
        return "\n\n".join(context_parts)
```

### 3. Response Post-Processor
```python
# app/services/personality/response_processor.py
import re
from typing import Optional

class ResponseProcessor:
    """
    Post-process model responses for consistency
    
    Handles model-specific quirks and enforces personality guidelines
    """
    
    def __init__(self, config: PersonalityConfig = MARGOT_PERSONALITY):
        self.config = config
    
    def process(
        self,
        response: str,
        model_provider: str
    ) -> str:
        """
        Process response for personality consistency
        
        Args:
            response: Raw model response
            model_provider: Provider name (openai, anthropic, etc.)
            
        Returns:
            Processed response
        """
        # Apply transformations
        response = self._normalize_formatting(response)
        response = self._adjust_tone(response, model_provider)
        response = self._handle_uncertainty(response)
        response = self._enforce_verbosity(response)
        
        return response
    
    def _normalize_formatting(self, text: str) -> str:
        """Normalize markdown and formatting"""
        # Ensure consistent code block formatting
        text = re.sub(r'```(\w+)\n', r'```\1\n', text)
        
        # Normalize list formatting
        text = re.sub(r'\n(\d+\.|\*|\-) ', r'\n\1 ', text)
        
        return text
    
    def _adjust_tone(self, text: str, provider: str) -> str:
        """
        Adjust tone based on provider quirks
        
        Claude tends to be more verbose and formal
        GPT-4 can be more direct
        Adjust to match Margot's personality
        """
        if provider == "anthropic":
            # Claude can be overly apologetic
            text = re.sub(
                r"I apologize, but I (can't|cannot|won't)",
                r"I \1",
                text,
                flags=re.IGNORECASE
            )
            text = re.sub(
                r"I'm sorry, but ",
                r"",
                text,
                flags=re.IGNORECASE
            )
        
        if provider == "openai":
            # GPT can be too robotic sometimes
            # Add slight warmth if missing
            pass
        
        return text
    
    def _handle_uncertainty(self, text: str) -> str:
        """Ensure transparent uncertainty handling"""
        if self.config.uncertainty_handling == "transparent about limitations":
            # Preserve uncertainty markers like "I'm not sure" or "I don't know"
            pass
        
        return text
    
    def _enforce_verbosity(self, text: str) -> str:
        """Enforce verbosity preferences"""
        if self.config.verbosity == "concise":
            # Could implement summarization here
            pass
        
        return text
```

### 4. Model-Specific Adapters
```python
# app/services/personality/model_adapters.py
from abc import ABC, abstractmethod
from typing import Dict, Any

class ModelAdapter(ABC):
    """Base adapter for model-specific personality handling"""
    
    @abstractmethod
    def adapt_system_prompt(self, base_prompt: str) -> str:
        """Adapt system prompt for specific model"""
        pass
    
    @abstractmethod
    def adapt_parameters(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Adapt generation parameters for model"""
        pass

class OpenAIAdapter(ModelAdapter):
    def adapt_system_prompt(self, base_prompt: str) -> str:
        # GPT-4 works well with structured prompts
        return base_prompt
    
    def adapt_parameters(self, params: Dict[str, Any]) -> Dict[str, Any]:
        # GPT-4 responds well to temperature control
        return params

class AnthropicAdapter(ModelAdapter):
    def adapt_system_prompt(self, base_prompt: str) -> str:
        # Claude prefers conversational system prompts
        # Add more conversational framing
        return f"{base_prompt}\n\nRemember to be direct and concise while maintaining warmth."
    
    def adapt_parameters(self, params: Dict[str, Any]) -> Dict[str, Any]:
        # Claude can be verbose, lower temperature slightly
        if "temperature" in params:
            params["temperature"] = max(0.5, params["temperature"] - 0.1)
        return params

class CustomModelAdapter(ModelAdapter):
    """Adapter for custom models like gpt-oss-120b, Kimi"""
    
    def adapt_system_prompt(self, base_prompt: str) -> str:
        # Custom models may need simpler prompts
        return base_prompt
    
    def adapt_parameters(self, params: Dict[str, Any]) -> Dict[str, Any]:
        return params

# Factory for adapters
MODEL_ADAPTERS = {
    "openai": OpenAIAdapter(),
    "anthropic": AnthropicAdapter(),
    "google": OpenAIAdapter(),  # Gemini similar to GPT
    "custom": CustomModelAdapter(),
}

def get_adapter(provider: str) -> ModelAdapter:
    """Get appropriate adapter for model provider"""
    return MODEL_ADAPTERS.get(provider, CustomModelAdapter())
```

### 5. Integration with LLM Service
```python
# app/services/llm_service.py (updates)
from app.services.personality.prompt_builder import PersonalityPromptBuilder
from app.services.personality.response_processor import ResponseProcessor
from app.services.personality.model_adapters import get_adapter

class LLMService:
    def __init__(self):
        self.prompt_builder = PersonalityPromptBuilder()
        self.response_processor = ResponseProcessor()
    
    async def stream_completion_with_personality(
        self,
        messages: list[dict],
        model: str = None,
        task_context: str = None,
        user_context: dict = None,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """Stream completion with personality system"""
        
        # Build system prompt with personality
        system_prompt = self.prompt_builder.build_system_prompt(
            task_context=task_context,
            user_context=user_context
        )
        
        # Get provider from model string
        provider = self._extract_provider(model)
        
        # Adapt system prompt for specific model
        adapter = get_adapter(provider)
        system_prompt = adapter.adapt_system_prompt(system_prompt)
        
        # Adapt parameters
        params = adapter.adapt_parameters(kwargs)
        
        # Prepend system message
        full_messages = [
            {"role": "system", "content": system_prompt},
            *messages
        ]
        
        # Stream with personality
        collected_response = []
        async for chunk in self.stream_completion(
            messages=full_messages,
            model=model,
            **params
        ):
            collected_response.append(chunk)
            yield chunk
        
        # Post-process complete response (for analytics/logging)
        complete_response = "".join(collected_response)
        processed = self.response_processor.process(
            complete_response,
            provider
        )
        
        # Log if significantly different (for tuning)
        if complete_response != processed:
            # Log difference for personality system tuning
            pass
    
    def _extract_provider(self, model: str) -> str:
        """Extract provider from model string"""
        if not model:
            model = settings.default_model
        
        if "gpt" in model.lower() or "openai" in model.lower():
            return "openai"
        elif "claude" in model.lower() or "anthropic" in model.lower():
            return "anthropic"
        elif "gemini" in model.lower():
            return "google"
        else:
            return "custom"
```

## Testing Strategy

### 1. Consistency Testing
```python
@pytest.mark.asyncio
async def test_personality_consistency():
    """Test that different models produce similar responses"""
    query = "How should I approach learning Rust?"
    
    models = ["gpt-4", "claude-3-5-sonnet-20241022", "gpt-oss-120b"]
    responses = []
    
    for model in models:
        response = await llm_service.get_completion_with_personality(
            messages=[{"role": "user", "content": query}],
            model=model
        )
        responses.append(response)
    
    # Analyze tone consistency (could use another LLM or heuristics)
    assert all_have_similar_tone(responses)
```

### 2. User Context Integration
```python
@pytest.mark.asyncio
async def test_user_context_integration():
    """Test that personality uses user context"""
    user_context = {
        "preferences": {"language": "Python", "framework": "FastAPI"},
        "recent_topics": ["MCP servers", "memory systems"]
    }
    
    response = await llm_service.get_completion_with_personality(
        messages=[{"role": "user", "content": "Help me build a new service"}],
        user_context=user_context
    )
    
    # Should mention Python/FastAPI since those are preferences
    assert "python" in response.lower() or "fastapi" in response.lower()
```

## Success Criteria

- [ ] Personality configuration system implemented
- [ ] System prompt builder creates consistent prompts
- [ ] Response post-processor normalizes output
- [ ] Model-specific adapters handle provider quirks
- [ ] Integration with memory system for user context
- [ ] Consistency tests pass across multiple models
- [ ] Personality configuration can be updated without code changes
- [ ] Logging tracks personality effectiveness

## Performance Impact

- Prompt overhead: ~200-500 tokens per request
- Post-processing: \u003c50ms
- No significant latency impact on streaming

## Dependencies

- 00-backend-002: LiteLLM Integration ✅
- 01-memory-001: Memory Architecture (for user context)

## Blocks

- Multiple other tickets benefit from personality system
- Essential for production user experience

## References

- Architectural guide: Memory and personality sections
- Character AI techniques
- System prompt engineering best practices

## Notes

**Critical**: The personality system is what makes Margot feel like "Margot" regardless of the underlying model. This is a differentiator from basic model-switching approaches.

**Tuning**: Start with explicit personality guidelines and iterate based on user feedback. Consider A/B testing different personality configurations.

**Future Enhancement**: Could add personality learning that adapts to individual user preferences over time (stored in procedural memory).
