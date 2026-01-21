# LR-014: Add Compression Layer with Cheap LLM

## Problem
The original V2 design called for a **compression layer** using cheap models (GPT-4o-mini) to extract facts from scraped content before the main researcher model analyzes it.

**Current (wrong):**
```
Search → Scrape → Extract facts with Grok 4.1 Fast → Done
```

**Original design:**
```
Search → Scrape → Compress with GPT-4o-mini (~$0.001/doc) → Analyze with Grok
```

V2 skips the compression step entirely and uses Grok for everything, which is more expensive.

## Files to Update

### `research_agents_v2.py`

**1. Add compressor_model to config:**
```python
@dataclass
class ResearchConfig:
    planner_model: str = "x-ai/grok-4.1-fast"
    researcher_model: str = "x-ai/grok-4.1-fast"
    compressor_model: str = "openai/gpt-4o-mini"  # ADD THIS - cheap for compression
    # ... rest of config
```

**2. Separate compression from analysis:**

Current `EXTRACT_PROMPT` does both compression AND analysis in one call. Split into two steps:

```python
class SubtopicResearcher:
    # Step 1: Compress (cheap model)
    COMPRESS_PROMPT = """Extract key facts from this content about "{title}".
    
Rules:
- Bullet points only, no prose
- Include specific numbers, dates, names, quotes
- Note source credibility
- Skip boilerplate, navigation, ads
- Max 50 bullet points

Content:
{content}"""

    # Step 2: Analyze (main model) - optional, or combine into synthesis
    ANALYZE_PROMPT = """Given these extracted facts about "{title}", provide:
1. Summary (2-3 sentences)
2. Key insights
3. Confidence assessment

Facts:
{facts}"""

    async def research_subtopic(self, subtopic, ...):
        # ... search and scrape ...
        
        # COMPRESSION STEP (cheap model)
        compress_response = await self.llm.get_completion(
            messages=[{"role": "user", "content": self.COMPRESS_PROMPT.format(
                title=subtopic.title,
                content="\n---\n".join(scraped)
            )}],
            model=self.config.compressor_model,  # GPT-4o-mini
            temperature=0.1,  # Low temp for factual extraction
            max_tokens=2000,
        )
        compressed_facts = self._parse_facts(compress_response.get("content", ""))
        
        # Emit compress complete event
        await emit_event(create_subtopic_compress_complete_event(...))
        
        # Return findings with compressed facts
        return SubtopicFindings(
            subtopic=subtopic,
            sources=sources,
            key_facts=compressed_facts,
            # summary and analysis can be done in synthesis phase
        )
```

### `orchestrator_v2.py`

**Update config to include compressor_model:**
```python
@dataclass
class LightResearchConfig:
    planner_model: str = "x-ai/grok-4.1-fast"
    researcher_model: str = "x-ai/grok-4.1-fast"
    compressor_model: str = "openai/gpt-4o-mini"  # ADD
    synthesis_model: str = "x-ai/grok-4.1-fast"
    # ... rest
    
    def to_research_config(self) -> ResearchConfig:
        return ResearchConfig(
            planner_model=self.planner_model,
            researcher_model=self.researcher_model,
            compressor_model=self.compressor_model,  # ADD
            # ...
        )
```

## Cost Comparison

| Step | Current | With Compression |
|------|---------|------------------|
| Plan | Grok ($0.002) | Grok ($0.002) |
| Compress (per doc) | Grok ($0.005) | GPT-4o-mini ($0.0005) |
| Synthesize | Grok ($0.003) | Grok ($0.003) |
| **Total (10 docs)** | **~$0.055** | **~$0.010** |

~5x cost reduction by using cheap model for compression.

## Model Options for Compression

Any of these work via OpenRouter:
- `openai/gpt-4o-mini` - Best quality/cost ratio
- `google/gemini-2.0-flash-exp:free` - Free but rate limited
- `deepseek/deepseek-chat` - Very cheap
- `meta-llama/llama-3.1-8b-instruct` - Open source, cheap

Recommend `openai/gpt-4o-mini` for reliability.

## Acceptance Criteria

- [ ] `compressor_model` config option exists
- [ ] Compression step uses cheap model (GPT-4o-mini)
- [ ] OpenRouter logs show GPT-4o-mini calls during research
- [ ] Analysis/synthesis still uses Grok 4.1 Fast
- [ ] Cost per research ~$0.01-0.02 (not $0.05+)

## Testing

1. Run Light Research query
2. Check OpenRouter dashboard
3. Should see: Grok calls (planning, synthesis) + GPT-4o-mini calls (compression)
4. Verify total cost is lower than before
