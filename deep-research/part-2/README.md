# Deep Research Part 2: Four-Specialized-Subagent Architecture

This implementation replaces the generic multi-perspective approach with four purpose-built research subagents, each with distinct roles and optimized models.

## Architecture Decision

**Chosen: Option B - Four Specialized Subagents**

Instead of spawning 3-5 generic "perspective" agents, we use four specialized agents that each bring unique value:

| Agent | Model | Role | Focus |
|-------|-------|------|-------|
| **Explorer** | GLM-4.6 | Broad Discovery | Cast wide net, find diverse sources, identify key entities |
| **Analyst** | Gemini 2.5 Flash Lite | Deep Analysis | Verify claims, check methodology, assess credibility |
| **Synthesizer** | DeepSeek V3 | Pattern Recognition | Find connections, identify themes, spot contradictions |
| **Specialist** | MiniMax-M2 | Domain Expert | Technical depth, terminology, expert sources |

**Orchestrator & Final Synthesis**: Grok 4.1 Fast (FREE, 2M context)

## Why This Approach?

1. **Complementary strengths** - Each agent does what it's best at
2. **Simpler architecture** - Fewer LLM calls than dynamic perspective spawning
3. **Lower latency** - Critical for <2 minute target
4. **Cost effective** - Grok 4.1 Fast is FREE for orchestration/synthesis
5. **Full tool access** - All 130+ tools available to each subagent

## Tool Access

Each subagent has access to the FULL tool suite:

### Web & Search (2 tools)
- `web_search` - Firecrawl web search
- `web_fetch` - Fetch full page content

### Google Cloud - Analytics (68 tools)
- GA4 reports, GSC queries, GMC products
- Gmail search/read
- Drive search/read
- Sheets read/write
- Calendar operations

### GitHub (26 tools)
- Repository search
- Code search
- Issue/PR management

### Desktop Commander (21 tools)
- File read/write
- Directory operations
- Process execution

### Memory System
- Semantic memory retrieval
- Episodic memory search
- Procedural workflow lookup

## Tickets

| Ticket | Title | Est. Time | Dependencies |
|--------|-------|-----------|--------------|
| DRP2-001 | Subagent Base Infrastructure | 2 hrs | None |
| DRP2-002 | Explorer Agent (GLM-4.6) | 1.5 hrs | DRP2-001 |
| DRP2-003 | Analyst Agent (Gemini 2.5 Flash Lite) | 1.5 hrs | DRP2-001 |
| DRP2-004 | Synthesizer Agent (DeepSeek V3) | 1.5 hrs | DRP2-001 |
| DRP2-005 | Specialist Agent (MiniMax-M2) | 1.5 hrs | DRP2-001 |
| DRP2-006 | Parallel Orchestration | 2 hrs | DRP2-002-005 |
| DRP2-007 | Grok Synthesis & Knowledge Graph | 2 hrs | DRP2-006 |
| DRP2-008 | API Endpoints & SSE Streaming | 1.5 hrs | DRP2-007 |
| DRP2-009 | React Research Dashboard | 2.5 hrs | DRP2-008 |
| DRP2-010 | Testing & Validation | 1.5 hrs | DRP2-009 |

**Total Estimated Time: 17.5 hours** (~2 focused days)

## Ticket Status

| Ticket | Status | Notes |
|--------|--------|-------|
| DR2-001 | ✅ IMPLEMENTED | Multi-model config + MultiModelClient |
| DRP2-001 | ✅ IMPLEMENTED | Base infrastructure & shared output format |
| DRP2-002 | ✅ IMPLEMENTED | Explorer agent (GLM-4.6) |
| DRP2-003 | ✅ IMPLEMENTED | Analyst agent (Gemini 2.5 Flash) |
| DRP2-004 | ✅ IMPLEMENTED | Synthesizer agent (DeepSeek V3) |
| DRP2-005 | ✅ IMPLEMENTED | Specialist agent (MiniMax-M2) |
| DRP2-006 | ✅ IMPLEMENTED | Parallel orchestration (SpecializedResearchOrchestrator) |
| DRP2-007 | ✅ IMPLEMENTED | Grok synthesis + KnowledgeGraph |
| DRP2-008 | ✅ IMPLEMENTED | API endpoints & SSE streaming |
| DRP2-009 | ✅ IMPLEMENTED | React research dashboard (useSpecializedResearch hook + components) |
| DRP2-010 | ✅ IMPLEMENTED | Testing & validation (48 tests, 100% pass) |

**10/10 tickets implemented! Deep Research Part 2 is COMPLETE**

## File Structure

```
margot-backend/
├── app/
│   ├── models/
│   │   └── research.py              # Pydantic models
│   ├── services/
│   │   └── deep_research/
│   │       ├── __init__.py
│   │       ├── config.py            # Model configs, prompts
│   │       ├── base_subagent.py     # Shared subagent infrastructure
│   │       ├── explorer.py          # Explorer agent (GLM-4.6)
│   │       ├── analyst.py           # Analyst agent (Gemini 2.5)
│   │       ├── synthesizer_agent.py # Synthesizer agent (DeepSeek)
│   │       ├── specialist.py        # Specialist agent (MiniMax)
│   │       ├── orchestrator.py      # Parallel execution coordinator
│   │       ├── synthesis.py         # Grok final synthesis
│   │       └── knowledge_graph.py   # Entity/relationship merging
│   └── routers/
│       └── research.py              # API endpoints

margot-ui/
├── src/
│   ├── components/
│   │   └── research/
│   │       ├── DeepResearchDashboard.tsx
│   │       ├── AgentStatusCard.tsx
│   │       ├── SourcesFeed.tsx
│   │       ├── FactsList.tsx
│   │       ├── KnowledgeGraph.tsx
│   │       └── ResearchReport.tsx
│   └── hooks/
│       └── useDeepResearch.ts
```

## Shared Output Format

All subagents return identical JSON structure for easy merging:

```json
{
  "agent": "explorer|analyst|synthesizer|specialist",
  "summary": "2-3 sentence overview of findings",
  "facts": [
    {
      "claim": "Specific factual claim",
      "confidence": 0.85,
      "sources": ["url1", "url2"],
      "date": "2025-01-15",
      "entities": ["Entity1", "Entity2"]
    }
  ],
  "sources": [
    {
      "url": "https://...",
      "title": "Source Title",
      "type": "academic|news|official|blog|social",
      "credibility": "high|medium|low",
      "date": "2025-01-15"
    }
  ],
  "entities": [
    {
      "name": "Entity Name",
      "type": "person|org|product|concept|event",
      "description": "Brief description"
    }
  ],
  "gaps": ["What couldn't be found"],
  "contradictions": ["Conflicting information found"]
}
```

## Performance Targets

| Metric | Target |
|--------|--------|
| Total research time | < 120 seconds |
| Explorer phase | < 30 seconds |
| Analyst phase | < 30 seconds |
| Synthesizer phase | < 30 seconds |
| Specialist phase | < 30 seconds |
| Grok synthesis | < 30 seconds |
| Sources collected | 20-50 |
| Facts extracted | 15-40 |
| Citation accuracy | > 95% |

## Cost Estimates (per research query)

| Component | Model | Est. Tokens | Cost |
|-----------|-------|-------------|------|
| Orchestrator | Grok 4.1 Fast | ~5K | $0.00 |
| Explorer | GLM-4.6 | ~8K | ~$0.01 |
| Analyst | Gemini 2.5 Flash Lite | ~8K | ~$0.005 |
| Synthesizer | DeepSeek V3 | ~8K | ~$0.005 |
| Specialist | MiniMax-M2 | ~8K | ~$0.01 |
| Final Synthesis | Grok 4.1 Fast | ~15K | $0.00 |
| **Total** | | ~52K | **~$0.03** |
