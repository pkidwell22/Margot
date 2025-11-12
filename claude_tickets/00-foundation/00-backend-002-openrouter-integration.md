# 00-backend-002: OpenRouter Integration for Multi-Model Access

## Implementation
```python
# app/services/llm_service.py
from openai import AsyncOpenAI
import os

class LLMService:
    def __init__(self):
        self.client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.getenv("OPENROUTER_API_KEY"),
            default_headers={
                "HTTP-Referer": "https://margot.app",
                "X-Title": "Margot AI Assistant"
            }
        )
        
        # Model aliases for your orchestration
        self.models = {
            "coordinator": "openai/gpt-oss-120b",
            "writer": "anthropic/claude-3-5-sonnet",
            "creative": "kimi/...",  # whatever the OpenRouter path is
            "fast": "openai/gpt-4o-mini"
        }
    
    async def stream_completion(self, messages, model=None):
        if model is None:
            model = self.models["coordinator"]
        
        stream = await self.client.chat.completions.create(
            model=model,
            messages=messages,
            stream=True
        )
        
        async for chunk in stream:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
```

That's literally all you need. No LiteLLM complexity.

## The Real Focus: Orchestration Logic

The *interesting* part of Margot isn't provider abstraction - it's:

1. **gpt-oss-120b as coordinator** deciding which model to use
2. **Multi-layered memory** system
3. **Workflow orchestration** (research → analyze → report)
4. **Personality consistency** across models
5. **MCP server integrations**

OpenRouter handles the boring provider stuff so you can focus on these differentiators.

## Revised Ticket Strategy

Keep everything else the same, just swap:
- ~~LiteLLM~~ → **OpenRouter**
- Saves ~8 hours of setup
- Simpler deployment
- One less dependency

Want me to rewrite the `00-backend-002` ticket with OpenRouter instead? It'll be much simpler and you can get to the Firecrawl MCP server (your priority) faster.