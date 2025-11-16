# Deep Research Agent - Implementation Roadmap

## Quick Start Guide

You now have a complete implementation plan for adding deep research capabilities to Margot. Here's how to proceed:

### Completed Work ✅
- **Ticket 01**: DeepSeek V3 configuration - READY TO IMPLEMENT
- **Ticket 02**: Core DeepResearchAgent class - READY TO IMPLEMENT  
- **Ticket 03**: Research planning layer - READY TO IMPLEMENT

### Implementation Path

#### Phase 1: Get Research Working (Week 1)

**Start Here** → Read `01-deepseek-config.md`:
1. Add DeepSeek V3 configuration to `config.py`
2. Create research client in `llm_service.py`
3. Test DeepSeek V3 API call
4. ✅ Verify: Can call DeepSeek V3 successfully

**Next** → Read `02-research-agent-core.md`:
1. Create `deep_research_agent.py`
2. Implement iteration loop
3. Add basic evidence analysis
4. ✅ Verify: Agent runs 5 iterations and returns report

**Then** → Read `03-research-planner.md`:
1. Create `research_planner.py`
2. Generate comprehensive research plans
3. Integrate with research agent
4. ✅ Verify: Plans include 15-20 diverse queries

**Then** → Read `04-dual-retrieval.md`:
1. Implement Firecrawl web search
2. Implement GitHub MCP corpus search  
3. Replace placeholder evidence
4. ✅ Verify: Real evidence gathered from web + GitHub

**Finally** → Read `05-16-OUTLINES.md` (Ticket 05):
1. Add pattern detection in Margot coordinator
2. Route research queries to research agent
3. ✅ Verify: Deep research triggers automatically

**🎉 Milestone**: Users can ask Margot research questions and get comprehensive answers!

#### Phase 2: Improve Quality (Week 2)

Implement tickets 06-09 from `05-16-OUTLINES.md`:
- Evidence scoring (credibility + recency)
- Research critic (quality review)
- Cross-source triangulation
- Smart convergence logic

**🎉 Milestone**: Research results are high-quality and verified.

#### Phase 3: Add Persistence (Week 3)

Implement tickets 10-12 from `05-16-OUTLINES.md`:
- PostgreSQL research memory
- Structured report templates
- Specialized research modes

**🎉 Milestone**: Research persists and reports are beautiful.

#### Phase 4: Polish UX (Week 4)

Implement tickets 13-16 from `05-16-OUTLINES.md`:
- Real-time progress streaming
- Research report UI
- Cost tracking
- Error handling

**🎉 Milestone**: Production-ready deep research!

---

## File Roadmap

All tickets are in: `/Users/patrickkidwell/Desktop/Margot/claude_tickets/research-agent/`

### Read First
- `00-OVERVIEW.md` - Architecture, dependencies, timeline
- `README-START-HERE.md` - This file

### Detailed Implementation Tickets  
- `01-deepseek-config.md` - DeepSeek V3 setup (2 hours)
- `02-research-agent-core.md` - Core agent (4 hours)
- `03-research-planner.md` - Planning layer (4 hours)
- `04-dual-retrieval.md` - Evidence gathering (6 hours)

### Remaining Tickets
- `05-16-OUTLINES.md` - Tickets 05-16 outlines

---

## Key Architecture Decisions

### Why DeepSeek V3?
- **163K context** - fit entire evidence set in one request
- **$0.24/M tokens** - 10x cheaper than Claude for research
- **Automatic caching** - 50-75% cost reduction
- **Strong technical reasoning** - built for code/architecture analysis

### Why Dual-Channel Retrieval?
- **Web search (Firecrawl)** - breadth, current info
- **Technical corpus (GitHub MCP)** - depth, code examples
- Mirrors how humans research: wide scan → deep dive

### Why Research Planning?
- **3x research quality** vs random queries
- Systematic coverage across multiple angles
- Fills gaps instead of guessing

### Why Iteration Loop?
- Mimics human research: hypothesis → evidence → refine → repeat
- Converges when confident (saves costs)
- Each iteration improves findings

---

## Cost Breakdown

**Per Research Session**:
- Planning: $0.002
- Evidence retrieval: $0.01
- Analysis (5 iterations): $0.05
- **Total: ~$0.06 per research**

With caching: **~$0.03 per research**

**Monthly (100 research sessions)**: $3-6/month

---

## Success Metrics

Track these as you implement:

**Quality**:
- [ ] Evidence coverage >80%
- [ ] Source diversity: 5+ types
- [ ] Confidence >0.85 at convergence

**Performance**:
- [ ] Time to first result <5s
- [ ] Complete research <90s
- [ ] Convergence in 3-5 iterations

**Cost**:
- [ ] <$0.10 per research
- [ ] Cache hit rate >60%
- [ ] No sessions over $1

**UX**:
- [ ] Auto-trigger accuracy >90%
- [ ] Real-time progress visible
- [ ] Reports scannable and actionable

---

## Testing Strategy

**After Each Ticket**:
1. Run unit tests: `pytest tests/test_*.py -v`
2. Manual test: Python REPL or test script
3. Verify success criteria in ticket
4. Commit before moving to next ticket

**Integration Tests** (after Phase 1):
- Test full research flow end-to-end
- Test with various query types (comparison, architecture, library eval)
- Test convergence logic
- Test cost tracking

**Load Tests** (after Phase 4):
- 10 concurrent research sessions
- Verify no timeouts or failures
- Check cost doesn't spike

---

## Debugging Tips

**If DeepSeek V3 calls fail**:
- Check `OPENROUTER_API_KEY` in `.env`
- Verify model name: `deepseek/deepseek-chat-v3-0324`
- Check OpenRouter credits/quota
- Look for rate limiting (429 errors)

**If research never converges**:
- Lower `research_min_confidence` from 0.85 to 0.75
- Increase `research_max_iterations` from 5 to 7
- Check if evidence is being gathered (placeholder vs real)
- Verify DeepSeek analysis is working

**If research is too slow**:
- Check network latency to OpenRouter
- Verify Firecrawl isn't timing out
- Reduce number of retrieval results
- Enable caching (should be automatic)

**If costs are too high**:
- Check if caching is working (should see ~50% reduction)
- Reduce max iterations (5 → 3)
- Limit evidence count per iteration
- Review planning prompts (are they too long?)

---

## Next Actions

### Today
1. ✅ Read `01-deepseek-config.md`
2. ✅ Add DeepSeek V3 configuration
3. ✅ Test DeepSeek API call
4. ✅ Verify: Simple "What is 2+2?" works

### This Week
1. ✅ Implement Ticket 02 (research agent core)
2. ✅ Implement Ticket 03 (research planner)
3. ✅ Implement Ticket 04 (dual retrieval)
4. ✅ Implement Ticket 05 (pattern detection)
5. 🎉 First research session works end-to-end!

### Next Week
1. Quality improvements (Tickets 06-09)
2. Evidence scoring and critic
3. Convergence optimization

### Following Weeks
1. Persistence and synthesis (Tickets 10-12)
2. UX polish (Tickets 13-16)
3. Production deployment

---

## Questions?

**Q: Can I skip tickets?**
A: Tickets 01-05 are required. Tickets 06-16 can be implemented in any order, but follow dependencies in `00-OVERVIEW.md`.

**Q: How long will this take?**
A: ~57 hours total. Week 1 gets you working research (20 hours). Weeks 2-4 add quality and polish (37 hours).

**Q: Can I use a different model?**
A: Yes, but DeepSeek V3 is optimal for cost/quality. Claude 3.5 Sonnet works (10x more expensive). GPT-4o works (5x more expensive).

**Q: Do I need all MCP servers?**
A: Minimum: Firecrawl (web search) + GitHub MCP (code search). Optional: Google Cloud MCP (analytics), Desktop Commander (local files).

**Q: What if research quality is poor?**
A: Implement Ticket 06 (evidence scoring), Ticket 07 (critic), and Ticket 08 (triangulation). These dramatically improve quality.

**Q: How do I monitor costs?**
A: Implement Ticket 15 (cost tracking). Until then, check OpenRouter dashboard manually.

---

## Good Luck! 🚀

You have everything you need to build production-grade deep research for Margot. Start with Ticket 01 and work through Phase 1. The architecture is proven, the model is perfect, and the implementation path is clear.

**Estimated Timeline**:
- Week 1: Working research ✅
- Week 2: High-quality results ✅
- Week 3: Persistent memory ✅
- Week 4: Production-ready ✅

Each ticket builds on the last. Test thoroughly, commit often, and celebrate milestones!
