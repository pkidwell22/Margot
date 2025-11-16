# Tickets 05-16: Brief Implementation Outlines

## Ticket 05: Pattern Detection & Integration with Margot

**Objective**: Auto-detect when user queries need deep research and route to research agent.

**Implementation**:
- Pattern detection in `chat.py` coordinator
- Triggers: temporal keywords ("current", "latest"), comparison requests, architecture questions
- User confirmation: "This looks like a deep research task. Should I investigate in depth?"
- Stream research progress to user

**Files**:
- `backend/app/routes/chat.py` - add pattern detection
- `backend/app/routes/research.py` - new research endpoint
- `frontend/src/services/research.ts` - research API client

**Success**: Deep research triggered automatically for 90% of research-appropriate queries.

---

## Ticket 06: Evidence Scoring System

**Objective**: Score evidence by credibility and recency.

**Implementation**:
- Credibility tiers: Official docs (1.0), arXiv (0.95), GitHub (0.9), blogs (0.7), forums (0.5)
- Recency factor: Decay score for old sources (>1 year = 0.5x multiplier)
- Combined score = credibility × recency

**File**: `backend/app/services/research/evidence_scorer.py`

**Success**: High-quality sources (docs, papers) ranked above low-quality (forums, Reddit).

---

## Ticket 07: Research Critic Layer

**Objective**: Review research quality before returning to user.

**Implementation**:
- Use DeepSeek V3 to critique findings
- Check for: missing considerations, outdated info, alternative options, evidence gaps
- Suggest improvements or additional research

**File**: `backend/app/services/research/research_critic.py`

**Success**: Critic identifies 80%+ of missing information or flawed reasoning.

---

## Ticket 08: Cross-Source Triangulation

**Objective**: Verify claims across multiple sources.

**Implementation**:
- Group similar claims from different sources
- Detect contradictions
- Highlight high-confidence (3+ sources agree) vs low-confidence (1 source only) findings

**File**: `backend/app/services/research/triangulation.py`

**Success**: Contradictions flagged, multi-source confirmations highlighted.

---

## Ticket 09: Confidence & Convergence System

**Objective**: Smart stopping criteria for research iterations.

**Implementation**:
- Confidence score based on: evidence count, source agreement, gap coverage
- Converge when: confidence >0.85 AND gaps empty OR max iterations reached
- Early stopping saves costs

**File**: Update `deep_research_agent.py` - enhance `_has_converged()`

**Success**: Research converges in 3-5 iterations (vs 7-10 without smart stopping).

---

## Ticket 10: Research Memory (PostgreSQL + pgvector)

**Objective**: Persist research findings for future reference.

**Implementation**:
- PostgreSQL table: `research_sessions`
- Columns: `id`, `query`, `final_hypothesis`, `confidence`, `evidence_json`, `created_at`
- pgvector for semantic search of past research
- 30-day hot cache, archive older

**Files**:
- `backend/app/services/research/research_memory.py`
- Database migration for `research_sessions` table

**Success**: Can retrieve past research by query similarity, reducing duplicate work.

---

## Ticket 11: Report Synthesis Templates

**Objective**: Generate beautifully formatted research reports.

**Implementation**:
- Markdown templates with sections: Executive Summary, Key Findings, Evidence Sources, Recommendations, Uncertainties
- Comparison tables for architecture comparisons
- Decision matrices for library evaluations

**File**: `backend/app/services/research/report_synthesizer.py`

**Success**: Reports are scannable, professional, actionable.

---

## Ticket 12: Specialized Research Modes

**Objective**: Domain-specific research strategies.

**Implementation**:
- **Architecture Comparison Mode**: Compare frameworks/libraries, score on performance/DX/ecosystem
- **Literature Review Mode**: Summarize papers, identify open problems
- **Code Understanding Mode**: Analyze repos, trace execution, find patterns

**File**: `backend/app/services/research/specialized_modes.py`

**Success**: Mode-specific research is 50% more thorough than generic research.

---

## Ticket 13: Streaming Progress Updates

**Objective**: Show research progress in real-time.

**Implementation**:
- SSE stream from research endpoint
- Events: `planning`, `searching`, `analyzing`, `converged`, `complete`
- Frontend displays progress bar and current step

**Files**:
- `backend/app/routes/research.py` - streaming endpoint
- `frontend/src/components/ResearchProgress.tsx` - progress UI

**Success**: Users see what research agent is doing, not stuck at loading spinner.

---

## Ticket 14: Research Report UI Components

**Objective**: Beautiful UI for research reports.

**Implementation**:
- Collapsible sections (Key Findings, Evidence, Recommendations)
- Confidence badge (color-coded by confidence level)
- Evidence source links
- Export to PDF/Markdown

**File**: `frontend/src/components/ResearchReport.tsx`

**Success**: Reports are easy to read and navigate.

---

## Ticket 15: Deep Research Cost Tracking

**Objective**: Monitor and alert on research costs.

**Implementation**:
- Track tokens per iteration
- Estimate cost per research session
- Alert if research exceeds $1 threshold
- Dashboard showing cost per day/week

**Files**:
- `backend/app/services/research/cost_tracker.py`
- Database table: `research_costs`

**Success**: Never surprised by costs, can optimize expensive queries.

---

## Ticket 16: Error Handling & Retries

**Objective**: Graceful handling of failures.

**Implementation**:
- Timeout handling: Research timeout after 5 minutes
- Retry logic: 1 retry for transient failures
- Fallback: Return partial results if research incomplete
- Error messages: User-friendly explanations

**Files**:
- Update `deep_research_agent.py` - add error handling
- `backend/app/core/exceptions.py` - custom exceptions

**Success**: Research never crashes, always returns something useful.

---

## Implementation Order

**Week 1**: 04 → 05 (Retrieval + Integration)
**Week 2**: 06 → 07 → 08 → 09 (Quality + Intelligence)
**Week 3**: 10 → 11 → 12 (Persistence + Synthesis)
**Week 4**: 13 → 14 → 15 → 16 (UX + Monitoring)

## Total Estimated Time: 57 hours
