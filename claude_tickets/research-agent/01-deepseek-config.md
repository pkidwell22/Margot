# Ticket 01: Add DeepSeek V3 Configuration for Research Agent

## Objective
Add DeepSeek V3 model configuration to enable deep research capabilities without disrupting existing Margot coordinator (Qwen3-235B).

## Context
- **Current**: Margot uses `qwen/qwen3-235b-a22b-2507` for all operations
- **New**: Add `deepseek/deepseek-chat-v3-0324` specifically for deep research tasks
- **Why DeepSeek V3**: 163K context window, $0.24/M input tokens, automatic caching, excellent technical reasoning

## Implementation

### File: `backend/app/config.py`

**Add new research-specific settings:**

```python
class Settings(BaseSettings):
    # Existing coordinator model (keep unchanged)
    coordinator_model: str = "qwen/qwen3-235b-a22b-2507"
    
    # NEW: Deep research agent model
    research_model: str = "deepseek/deepseek-chat-v3-0324"
    research_max_context: int = 163840  # DeepSeek V3's context window
    research_max_iterations: int = 5  # Research depth (iterations)
    research_min_confidence: float = 0.85  # Stop when confidence reached
    research_timeout_seconds: int = 300  # 5 minutes max per research session
    
    # Research cost tracking
    research_cost_alert_threshold: float = 1.0  # Alert if research costs > $1
    
    class Config:
        env_file = ".env"
        case_sensitive = False
```

**Add to `.env.example`:**

```bash
# Research Agent Configuration
RESEARCH_MODEL=deepseek/deepseek-chat-v3-0324
RESEARCH_MAX_CONTEXT=163840
RESEARCH_MAX_ITERATIONS=5
RESEARCH_MIN_CONFIDENCE=0.85
RESEARCH_TIMEOUT_SECONDS=300
RESEARCH_COST_ALERT_THRESHOLD=1.0
```

### File: `backend/app/services/llm_service.py`

**Add research client initialization:**

```python
from openai import AsyncOpenAI
from app.config import settings

class LLMService:
    def __init__(self):
        # Existing coordinator client (keep unchanged)
        self.coordinator_client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.openrouter_api_key,
            timeout=10.0,
            max_retries=0
        )
        
        # NEW: Research agent client
        self.research_client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.openrouter_api_key,
            timeout=settings.research_timeout_seconds,
            max_retries=1  # One retry for research (longer timeouts)
        )
    
    async def coordinator_chat(self, messages, tools=None, stream=True):
        """Existing coordinator method - unchanged"""
        return await self.coordinator_client.chat.completions.create(
            model=settings.coordinator_model,
            messages=messages,
            tools=tools,
            stream=stream
        )
    
    # NEW: Research agent method
    async def research_chat(
        self, 
        messages: list, 
        temperature: float = 0.2,
        max_tokens: int = 4000
    ):
        """
        Call DeepSeek V3 for deep research tasks.
        
        Lower temperature (0.2) for accuracy in research.
        Max tokens allows for detailed analysis.
        """
        return await self.research_client.chat.completions.create(
            model=settings.research_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=False  # Research uses non-streaming for complete analysis
        )
```

### Testing

**Create test file: `backend/tests/test_research_config.py`**

```python
import pytest
from app.config import settings
from app.services.llm_service import LLMService

def test_research_model_configured():
    """Verify research model is set to DeepSeek V3"""
    assert settings.research_model == "deepseek/deepseek-chat-v3-0324"
    assert settings.research_max_context == 163840
    assert settings.research_max_iterations == 5

@pytest.mark.asyncio
async def test_research_client_initialization():
    """Verify research client initializes correctly"""
    llm_service = LLMService()
    assert llm_service.research_client is not None
    assert llm_service.coordinator_client is not None  # Existing client unchanged

@pytest.mark.asyncio
async def test_research_chat_call():
    """Test basic research chat call to DeepSeek V3"""
    llm_service = LLMService()
    
    response = await llm_service.research_chat(
        messages=[
            {"role": "user", "content": "What is 2+2?"}
        ]
    )
    
    assert response is not None
    assert response.choices[0].message.content is not None
    assert "4" in response.choices[0].message.content
```

**Run tests:**

```bash
cd backend
pytest tests/test_research_config.py -v
```

## Verification Checklist

- [ ] `backend/app/config.py` has research model settings
- [ ] `.env.example` includes research configuration variables
- [ ] `backend/app/services/llm_service.py` has `research_client` initialized
- [ ] `research_chat()` method created and works
- [ ] Existing `coordinator_chat()` unchanged and still works
- [ ] Tests pass for research config
- [ ] Test call to DeepSeek V3 succeeds (verify API key works)

## Success Criteria

1. ✅ DeepSeek V3 configured as `research_model`
2. ✅ Separate `research_client` initialized (doesn't affect coordinator)
3. ✅ Can make successful API calls to DeepSeek V3
4. ✅ Existing Margot coordinator functionality unchanged
5. ✅ Research timeout set to 5 minutes (vs 10s for coordinator)
6. ✅ All tests pass

## Cost Impact

**Before**: $0 (no research agent)

**After**: 
- Research test call: ~$0.0002
- Each research session: ~$0.03-0.10 (with caching)

## Next Ticket

After this ticket is complete, proceed to **Ticket 02: Create Core DeepResearchAgent Class** which will use this configuration to build the research agent.

## Notes

- **No breaking changes** - This only adds new configuration, doesn't modify existing behavior
- **DeepSeek V3 context window (163K)** is 5x larger than Qwen3's 32K - critical for research
- **Automatic caching** - OpenRouter handles this for DeepSeek, reducing costs by ~50-75%
- **Lower temperature (0.2)** - Research needs accuracy over creativity
