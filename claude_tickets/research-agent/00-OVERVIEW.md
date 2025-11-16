# Deep Research Agent Implementation Plan - Overview

## Project Goal
Add deep research capabilities to Margot using DeepSeek V3 (163K context, $0.24/M tokens) for systematic technical investigation.

## Architecture Summary

**Two-Model System**:
- **Margot Coordinator**: `qwen/qwen3-235b-a22b-2507` - handles normal chat, task routing
- **Research Agent**: `deepseek/deepseek-chat-v3-0324` - handles deep research tasks

**Research Agent Components**:
1. **Research Planner** - generates comprehensive research strategies
2. **Dual-Channel Retrieval** - web search (Firecrawl) + technical corpus (GitHub MCP)
3. **Evidence Scorer** - credibility ranking and temporal filtering
4. **Critic Layer** - quality review and completeness checks
5. **Research Memory** - persistent findings storage (PostgreSQL + pgvector)
6. **Report Synthesizer** - structured output generation

## Implementation Phases

### Phase 1: Foundation (Tickets 01-05) - WEEK 1
**Goal**: Basic research agent with planning and retrieval

- [x] **01-deepseek-config.md** - ✅ COMPLETE - Add DeepSeek V3 configuration
- [x] **02-research-agent-core.md** - ✅ COMPLETE - Core agent class with iteration loop
- [x] **03-research-planner.md** - ✅ COMPLETE - Research planning layer
- [ ] **04-dual-retrieval.md** - Dual-channel evidence gathering
- [ ] **05-pattern-detection.md** - Trigger deep research from Margot

**Deliverable**: Users can manually trigger deep research, agent generates comprehensive plans and gathers evidence.

### Phase 2: Quality & Intelligence (Tickets 06-09) - WEEK 2
**Goal**: Evidence scoring, critic review, convergence logic

- [ ] **06-evidence-scorer.md** - Credibility scoring and temporal filtering
- [ ] **07-critic-layer.md** - Research quality review
- [ ] **08-triangulation.md** - Cross-source verification
- [ ] **09-confidence-system.md** - Convergence and confidence thresholds

**Deliverable**: Research agent produces high-quality, verified results with confidence scores.

### Phase 3: Persistence & Synthesis (Tickets 10-12) - WEEK 3
**Goal**: Memory storage, report generation, specialized modes

- [ ] **10-research-memory.md** - PostgreSQL + pgvector storage
- [ ] **11-report-synthesis.md** - Structured report templates
- [ ] **12-specialized-modes.md** - Architecture comparison, library evaluation

**Deliverable**: Research findings persist across sessions, beautifully formatted reports.

### Phase 4: Polish & Integration (Tickets 13-16) - WEEK 4
**Goal**: UX improvements, cost tracking, error handling

- [ ] **13-streaming-progress.md** - Real-time progress updates
- [ ] **14-ui-components.md** - Research report UI
- [ ] **15-cost-tracking.md** - Deep research cost monitoring
- [ ] **16-error-handling.md** - Timeouts, retries, graceful degradation

**Deliverable**: Production-ready deep research with great UX and monitoring.

## Ticket Status

| Ticket | Title | Status | Priority | Estimated Time |
|--------|-------|--------|----------|----------------|
| 01 | DeepSeek Config | ✅ Complete | P0 | 2 hours |
| 02 | Research Agent Core | ✅ Complete | P0 | 4 hours |
| 03 | Research Planner | ✅ Complete | P0 | 4 hours |
| 04 | Dual-Channel Retrieval | 🔲 Pending | P0 | 6 hours |
| 05 | Pattern Detection | 🔲 Pending | P0 | 3 hours |
| 06 | Evidence Scorer | 🔲 Pending | P1 | 4 hours |
| 07 | Critic Layer | 🔲 Pending | P1 | 3 hours |
| 08 | Triangulation | 🔲 Pending | P1 | 3 hours |
| 09 | Confidence System | 🔲 Pending | P1 | 2 hours |
| 10 | Research Memory | 🔲 Pending | P2 | 5 hours |
| 11 | Report Synthesis | 🔲 Pending | P2 | 4 hours |
| 12 | Specialized Modes | 🔲 Pending | P2 | 4 hours |
| 13 | Streaming Progress | 🔲 Pending | P2 | 3 hours |
| 14 | UI Components | 🔲 Pending | P3 | 4 hours |
| 15 | Cost Tracking | 🔲 Pending | P3 | 3 hours |
| 16 | Error Handling | 🔲 Pending | P3 | 3 hours |

**Total Estimated Time**: ~57 hours (~2 weeks for one developer)

## Key Dependencies

```
01-deepseek-config
  ↓
02-research-agent-core
  ↓
03-research-planner
  ↓
04-dual-retrieval ──→ 05-pattern-detection
  ↓                     ↓
06-evidence-scorer    (Integrate with Margot)
  ↓
07-critic-layer
  ↓
08-triangulation
  ↓
09-confidence-system
  ↓
10-research-memory ──→ 11-report-synthesis
  ↓                     ↓
12-specialized-modes  13-streaming-progress
                        ↓
                      14-ui-components
                        ↓
                      15-cost-tracking
                        ↓
                      16-error-handling
```

## Cost Estimates

**Per Research Session**:
- Without caching: ~$0.10-0.15
- With caching (automatic): ~$0.05-0.08
- Planning overhead: +$0.002 per plan

**Monthly (100 research sessions)**:
- Without optimization: ~$15/month
- With caching + smart planning: ~$5-8/month

## Success Metrics

**Research Quality**:
- [ ] Evidence coverage: >80% (vs ~40% without planning)
- [ ] Source diversity: 5+ different source types per research
- [ ] Confidence threshold: >0.85 for convergence
- [ ] Time to convergence: 3-5 iterations (vs 7-10 random)

**Performance**:
- [ ] Time to first result: <5 seconds
- [ ] Complete research: 30-90 seconds
- [ ] Cost per research: <$0.10
- [ ] Cache hit rate: >60%

**User Experience**:
- [ ] Automatic trigger detection: >90% accuracy
- [ ] Progress visibility: Real-time updates
- [ ] Report readability: Structured, scannable format
- [ ] Error recovery: Graceful degradation

## File Structure

```
backend/
├── app/
│   ├── config.py                          # Settings (Ticket 01)
│   ├── services/
│   │   ├── llm_service.py                # LLM clients (Ticket 01)
│   │   └── research/
│   │       ├── __init__.py
│   │       ├── deep_research_agent.py    # Core agent (Ticket 02)
│   │       ├── research_planner.py       # Planning (Ticket 03)
│   │       ├── dual_retrieval.py         # Retrieval (Ticket 04)
│   │       ├── evidence_scorer.py        # Scoring (Ticket 06)
│   │       ├── research_critic.py        # Critic (Ticket 07)
│   │       ├── triangulation.py          # Verification (Ticket 08)
│   │       ├── research_memory.py        # Storage (Ticket 10)
│   │       └── report_synthesizer.py     # Reports (Ticket 11)
│   └── routes/
│       └── research.py                   # API endpoints (Ticket 05, 13)
├── tests/
│   ├── test_deep_research_agent.py
│   ├── test_research_planner.py
│   ├── test_dual_retrieval.py
│   └── ...
└── ...

frontend/
├── src/
│   ├── components/
│   │   ├── ResearchProgress.tsx          # Progress UI (Ticket 13)
│   │   └── ResearchReport.tsx            # Report UI (Ticket 14)
│   └── services/
│       └── research.ts                   # Research API client (Ticket 05)
```

## Next Steps

1. **Start with Ticket 04**: Dual-Channel Retrieval
   - Implement Firecrawl web search integration
   - Implement GitHub MCP corpus search
   - Use research plans from Ticket 03

2. **Then Ticket 05**: Pattern Detection
   - Add trigger logic in Margot coordinator
   - Route deep research queries to research agent
   - Stream progress back to user

3. **Then Phase 2**: Quality improvements
   - Evidence scoring ensures credibility
   - Critic layer validates completeness
   - Triangulation verifies accuracy

## Questions & Decisions

**Q**: Should research be triggered automatically or manually?
**A**: Pattern-based automatic trigger with user confirmation (Ticket 05)

**Q**: How many iterations before giving up?
**A**: Max 5 iterations or 85% confidence, whichever comes first (configurable)

**Q**: Store all research or just recent?
**A**: Store all with 30-day hot cache, archive older (Ticket 10)

**Q**: Show research progress to user?
**A**: Yes, stream real-time updates (Ticket 13)

## Notes

- **DeepSeek V3's 163K context** eliminates need for chunking in most cases
- **Automatic caching** on OpenRouter reduces costs by 50-75%
- **Planning layer is critical** - triples research quality vs random queries
- **Dual-channel retrieval** ensures both breadth (web) and depth (technical corpus)
- **Memory persistence** enables cumulative knowledge building
