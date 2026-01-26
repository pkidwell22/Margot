# Deep Research V3 Roadmap

## Vision

Evolve Deep Research V2 from a prompt-guided research system to a structurally-enforced, production-grade research agent that rivals OpenAI Deep Research and Perplexity Pro.

## Current State (V2)

- 4 parallel researcher agents with ReAct loops
- Round 1 independent research + Round 2 cross-pollination
- Worker compression for web search results (70-85% token savings)
- Source credibility tiers (prompt-guided, not enforced)
- Regex-based report parsing (brittle)
- In-memory state management

## Target State (V3)

- Structured JSON outputs eliminating regex parsing
- Source capture at tool execution time with shared registry
- Validation gates with automatic repair passes
- Worker digests for Round 2 (currently scaffolded but unused)
- Source-weighted synthesis
- Optional: Source following (fetch referenced documents)

---

## Phase 1: Structural Reliability

**Goal:** Eliminate brittle regex parsing, capture sources properly, enforce quality gates.

**Estimated Time:** 8-12 hours

| Ticket | Title | Priority | Est. Hours |
|--------|-------|----------|------------|
| DRV3-001 | Structured JSON outputs for agent reports | P0 | 3-4 |
| DRV3-002 | Source capture at tool execution time | P0 | 2-3 |
| DRV3-003 | Shared source registry with normalized citations | P1 | 2-3 |
| DRV3-004 | Validation gates with repair passes | P1 | 2-3 |

---

## Phase 2: Research Depth

**Goal:** Improve research quality through better cross-pollination and source handling.

**Estimated Time:** 6-10 hours

| Ticket | Title | Priority | Est. Hours |
|--------|-------|----------|------------|
| DRV3-005 | Wire up worker digests for Round 2 | P0 | 1-2 |
| DRV3-006 | Source-weighted synthesis | P1 | 2-3 |
| DRV3-007 | Query refinement on poor initial results | P2 | 2-3 |
| DRV3-008 | Source following (fetch referenced docs) | P2 | 3-4 |

---

## Phase 3: Polish & Robustness (Optional)

**Goal:** Production hardening for scale and reliability.

**Estimated Time:** 8-12 hours

| Ticket | Title | Priority | Est. Hours |
|--------|-------|----------|------------|
| DRV3-009 | Persistent session state (Redis/Postgres) | P2 | 3-4 |
| DRV3-010 | Per-research event bus (replace global emit) | P2 | 2-3 |
| DRV3-011 | Retry/backoff for tool and LLM calls | P2 | 2-3 |
| DRV3-012 | Research quality metrics and logging | P3 | 2-3 |

---

## Dependencies

```
DRV3-001 (Structured outputs)
    └── DRV3-002 (Source capture) 
        └── DRV3-003 (Source registry)
            └── DRV3-006 (Source-weighted synthesis)

DRV3-004 (Validation gates) - Independent

DRV3-005 (Worker digests) - Independent, quick win

DRV3-007 (Query refinement) - Independent
    └── DRV3-008 (Source following)
```

---

## Success Metrics

| Metric | Current (V2) | Target (V3) |
|--------|--------------|-------------|
| Source extraction accuracy | ~70% (regex) | 99%+ (structured) |
| Citation consistency | Variable | 100% normalized |
| Minimum search enforcement | Prompt-guided | Code-enforced |
| Cross-pollination quality | LLM summaries | Worker digests |
| Source credibility in synthesis | Not weighted | Tier-weighted |

---

## Files to Modify

**Primary:**
- `researcher_agent.py` - Structured outputs, source capture, validation
- `cross_pollination.py` - Worker digest integration
- `synthesis_service.py` - Source-weighted synthesis
- `models.py` - New structured output models

**Secondary:**
- `main_orchestrator.py` - Validation gate orchestration
- `tool_access.py` - Source capture hooks
- `worker_service.py` - Minor adjustments for digest usage

---

## Notes

- All changes should be backward-compatible with V2 during development
- Feature flags for new behaviors until stable
- Prioritize Phase 1 completion before Phase 2
- Phase 3 is optional for single-user desktop deployment
