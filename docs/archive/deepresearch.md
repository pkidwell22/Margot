# Deep Research V2 - System Architecture

Margot's premium research feature that produces comprehensive, multi-perspective reports on complex topics. Uses 4 parallel AI researcher agents, each investigating a different angle of the same question.

**Estimated time:** 2-3 minutes
**Estimated cost:** ~$0.02 per query

---

## High-Level Flow

```
User Query
    │
    ▼
┌─────────────────────────────────┐
│  1. QUALIFYING QUESTIONS        │  Optional - clarify ambiguous queries
│     (Grok 4.1)                  │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│  2. ANGLE GENERATION            │  Generate 4 distinct research perspectives
│     (Grok 4.1)                  │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│  3. ROUND 1: PARALLEL RESEARCH  │  4 agents research independently
│     ┌───────┬───────┬───────┐   │  Each performs 5-12 searches
│     │Agent 1│Agent 2│Agent 3│   │  Each produces 500-1500 word report
│     │Agent 4│       │       │   │
│     └───────┴───────┴───────┘   │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│  4. ROUND 2: CROSS-POLLINATION  │  Agents explore connections to
│     (1-3 additional searches)   │  other agents' findings
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│  5. FINAL SYNTHESIS             │  Unified report with consensus,
│     (Grok 4.1)                  │  disagreements, and insights
└─────────────────────────────────┘
```

---

## Phase 1: Qualifying Questions

**Purpose:** Clarify ambiguous queries before research begins.

When a user submits a vague query like "Tell me about AI", the orchestrator may ask 2-3 clarifying questions:
- "Are you interested in AI for business applications or technical implementation?"
- "What industry context matters most to you?"
- "Are you looking for current state or future predictions?"

**Configuration:**
- Enabled by default (`enable_qualifying_questions: True`)
- Maximum 3 questions
- Triggers on keywords: "research", "tell me about", "explain", "investigate"

**Skip conditions:** Clear queries with specific patterns (what is, how does, why did) proceed directly to angle generation.

---

## Phase 2: Angle Generation

The orchestrator analyzes the query and generates **4 distinct research perspectives**.

**Example:** Query "What are the implications of AI in healthcare?"

| Angle | Title | Focus |
|-------|-------|-------|
| 1 | Clinical Applications & Patient Outcomes | How AI improves diagnostics, treatment |
| 2 | Regulatory & Ethical Framework | FDA approval, privacy, liability |
| 3 | Economic Impact & Healthcare Costs | Cost savings, job displacement |
| 4 | Technical Implementation Challenges | Data quality, integration, security |

Each angle includes:
- **Title:** Short descriptive name
- **Description:** 2-3 sentence explanation
- **Key Questions:** 3-5 specific questions to answer
- **Suggested Search Types:** What kinds of sources to prioritize

---

## Phase 3: Round 1 - Parallel Research

Four researcher agents work **simultaneously**, each assigned one angle.

### 5-Phase Research Methodology

Each agent follows a structured approach:

| Phase | Searches | Purpose |
|-------|----------|---------|
| 1. Scope Definition | 0 | Define what success looks like |
| 2. Broad Discovery | 1-3 | Map the landscape, identify key entities |
| 3. Deep Dive | 4-7 | Primary sources, data, specific entities |
| 4. Verification & Critique | 8-10 | **REQUIRED criticism search**, counterarguments |
| 5. Synthesis | 11-12 | Final connections, report writing |

### Search Requirements

- **Minimum:** 5 searches
- **Maximum:** 12 searches
- **MANDATORY:** At least 1 criticism/counterargument search

### 8 Search Strategy Categories

| Strategy | Purpose | Example Queries |
|----------|---------|-----------------|
| Definitional | Basic concepts | "{topic} definition", "what is {topic}" |
| Evidential | Data & research | "{topic} research studies", "{topic} statistics" |
| Critical | Counterarguments | "{topic} criticism", "arguments against {topic}" |
| Comparative | Alternatives | "{topic} vs", "pros cons" |
| Temporal | Historical | "{topic} history", "recent developments 2024" |
| Expert | Authoritative | "site:edu {topic}", "peer reviewed" |
| Stakeholder | Perspectives | "who benefits from {topic}", "who opposes" |
| Entity-specific | Deep dives | "{discovered_person} {topic}" |

### Available Tools

**Web Tools:**
- `web_search` - Search the web
- `web_fetch` - Fetch full page content

**Knowledge Sources:** (LLM chooses which to use)
- `lookup_wikipedia` - Encyclopedic background (Tier 2)
- `search_arxiv` - Academic preprints in CS/physics/math (Tier 1)
- `search_pubmed` - Medical peer-reviewed research (Tier 1)
- `search_stackexchange` - Programming Q&A (Tier 3)
- `search_news` - Current events (Tier 2)

**Other Read-Only Tools:**
- Google Analytics, Gmail, Drive, Sheets, Calendar (read-only)
- GitHub search and file reading
- Local file reading

### Report Format

Each agent produces a markdown report:

```markdown
# [Angle Title]: [Descriptive Report Title]

## Executive Summary
[2-3 sentences - the single most important finding]

## Key Questions Investigated
- Question 1
- Question 2
- Question 3

## Findings

### Finding 1: [Clear declarative statement]
**Evidence:** [Specific data, quotes, facts]
**Sources:** [Source names with Tier ratings]
**Confidence:** High/Medium/Low
**Implications:** [What this means]

### Finding 2: ...
### Finding 3: ...

## Contradictions & Debates
- [Where sources disagree]
- [Unresolved questions]

## Information Gaps
- [What couldn't be determined]
- [What needs more research]

## Novel Insights
- [Connections YOU identified]
- [Patterns across sources]

## Sources
1. [Source Name](URL) - **Tier X** - [Contribution]
2. ...
```

---

## Source Credibility Tiers

All sources are rated on a 4-tier system:

| Tier | Name | Examples |
|------|------|----------|
| **Tier 1** | Primary/Official | Peer-reviewed journals, .gov sites, Reuters, AP, BBC, NYT, WSJ |
| **Tier 2** | Expert/Reputable | .edu sites, Gartner, McKinsey, investigative journalism |
| **Tier 3** | Community/Secondary | Wikipedia, press releases, expert blogs, forums |
| **Tier 4** | Use Cautiously | Social media, anonymous sources, outdated content, biased sources |

---

## Phase 4: Round 2 - Cross-Pollination

After Round 1, agents exchange summaries and explore **connections between findings**.

Each agent:
1. Receives summaries from the other 3 agents
2. Performs 1-3 additional searches exploring connections
3. Identifies relationships: **supports**, **contradicts**, **extends**, or **questions**

**Example Output:**
```markdown
### Connection to Agent 2 (Regulatory Framework)
**Type:** Extends
**Description:** The clinical AI applications I found are heavily
constrained by the FDA approval timeline Agent 2 identified...
```

**Configuration:**
- Can be disabled (`round_2.enabled: False`)
- 30-second timeout per agent
- Falls back to Round 1 report if Round 2 fails

---

## Phase 5: Final Synthesis

The synthesis service combines all 4 reports into a unified analysis.

**Synthesis includes:**
- **Executive Summary:** High-level overview
- **Consensus Findings:** What multiple agents agree on
- **Disagreements:** Conflicts and tensions between findings
- **Cross-Cutting Insights:** Patterns that emerge from combining all perspectives
- **Remaining Questions:** Gaps not covered
- **Actionable Conclusions:** Practical takeaways

---

## Worker Compression (Cost Optimization)

**Problem:** Web search results are verbose. Sending raw HTML to expensive LLMs wastes tokens.

**Solution:** A cheap "worker" LLM (gpt-4o-mini at $0.15/M tokens) compresses web results before the researcher sees them.

**Compression ratio:** 70-85% reduction in token usage

**What it extracts:**
- Key claims and facts
- Named entities (people, organizations, dates)
- Credibility indicators
- Relevance score

---

## Real-Time Progress (SSE Events)

The frontend receives real-time updates via Server-Sent Events:

| Event | When |
|-------|------|
| `deep_v2_qualifying` | Clarifying questions generated |
| `deep_v2_angles_generated` | 4 angles created |
| `deep_v2_agent_started` | Agent begins research |
| `deep_v2_agent_search` | Agent performs a search |
| `deep_v2_agent_report_chunk` | Report text streaming |
| `deep_v2_round1_complete` | All 4 agents done |
| `deep_v2_round2_started` | Cross-pollination begins |
| `deep_v2_synthesis_chunk` | Final synthesis streaming |
| `deep_v2_complete` | Everything done |

---

## Configuration

### Main Settings (`config.py`)

```python
DEEP_RESEARCH_V2_CONFIG = {
    # Timing
    "max_total_time_seconds": 360,      # 6 min total
    "per_agent_timeout_seconds": 180,   # 3 min per agent

    # Research Requirements
    "min_searches": 5,
    "max_searches": 12,
    "require_criticism_search": True,

    # Report Requirements
    "min_report_words": 500,
    "max_report_words": 1500,

    # Round 2
    "round_2": {
        "enabled": True,
        "max_additional_searches": 3,
        "timeout_seconds": 30,
    },
}
```

### Agent Configuration

```python
RESEARCHER_CONFIGS = {
    "agent_1": ResearcherConfig(
        model="x-ai/grok-4.1-fast:free",
        name="Researcher Alpha",
        min_searches=5,
        max_searches=12,
        timeout_seconds=120,
        temperature=0.3,
    ),
    # agent_2, agent_3, agent_4 similar
}
```

---

## File Structure

```
app/services/deep_research_v2/
├── main_orchestrator.py      # Main entry point, coordinates flow
├── orchestrator.py           # Query analysis, angle generation
├── researcher_agent.py       # Individual researcher implementation
├── cross_pollination.py      # Round 2 cross-reference logic
├── synthesis_service.py      # Final synthesis generation
├── summary_extractor.py      # Extract summaries for Round 2
├── search_strategy.py        # 8 search strategy categories
├── source_assessor.py        # 4-tier credibility system
├── worker_service.py         # Token compression (70-85% savings)
├── tool_access.py            # Read-only tool filtering
├── models.py                 # 20+ Pydantic data models
├── config.py                 # All configuration
├── prompt_manager.py         # Load prompt templates
└── knowledge_sources/
    ├── base.py               # Abstract KnowledgeSource class
    ├── router.py             # Registry (no routing logic)
    ├── wikipedia.py          # Wikipedia API client
    ├── arxiv.py              # arXiv API client
    ├── pubmed.py             # PubMed API client
    ├── stackexchange.py      # Stack Exchange API client
    └── newsapi.py            # NewsAPI client

app/routers/
└── deep_research_v2.py       # FastAPI endpoints

prompts/
├── deep_research_agent.txt       # Researcher system prompt
├── deep_research_orchestrator.txt # Orchestrator prompt
└── deep_research_synthesis.txt   # Synthesis prompt
```

---

## API Endpoints

### Start Research
```
POST /api/deep-research-v2/start
Body: { "query": "...", "user_id": "...", "connection_id": "..." }
Response: { "research_id": "uuid", "status": "started" | "needs_clarification" }
```

### Continue After Clarification
```
POST /api/deep-research-v2/continue
Body: { "research_id": "...", "clarifications": {...} }
```

### Stream Progress
```
GET /api/deep-research-v2/stream/{research_id}
Response: Server-Sent Events stream
```

### Get Status
```
GET /api/deep-research-v2/status/{research_id}
```

### Get Final Report
```
GET /api/deep-research-v2/report/{research_id}
```

---

## Key Design Decisions

1. **4 Parallel Agents:** Research happens simultaneously, not sequentially. This provides diverse perspectives and reduces total time.

2. **Mandatory Criticism Search:** At least one search MUST look for counterarguments. This prevents confirmation bias.

3. **LLM-Driven Tool Selection:** Agents choose which knowledge sources to use based on context. No hardcoded routing rules.

4. **Worker Compression:** Cheap LLM compresses web results before expensive researcher sees them. Saves 70-85% on token costs.

5. **Read-Only Tool Access:** Agents can gather information but cannot modify anything (no sending emails, creating files, etc.).

6. **5-Phase Methodology:** Structured approach ensures thorough coverage from scope definition through synthesis.

7. **8 Search Strategies:** Ensures research isn't shallow - must cover definitional, evidential, critical, and other angles.

8. **4-Tier Credibility:** All sources rated. Reports must prioritize Tier 1-2 sources.

9. **Round 2 Cross-Pollination:** Agents explore connections between their findings and others'. Optional but enabled by default.

10. **Event Buffering:** SSE events are buffered if client hasn't connected yet, then drained when it does. No events lost.

---

## Cost Breakdown

| Component | Model | Cost |
|-----------|-------|------|
| Orchestrator | Grok 4.1 Fast | FREE |
| 4x Researcher Agents | Grok 4.1 Fast | FREE |
| Worker Compression | GPT-4o-mini | ~$0.01 |
| Synthesis | Grok 4.1 Fast | FREE |
| **Total** | | **~$0.02** |

---

## Timing Breakdown

| Phase | Typical Duration |
|-------|------------------|
| Qualifying Questions | 5-10s (if needed) |
| Angle Generation | 5-10s |
| Round 1 (4 agents parallel) | 60-90s |
| Round 2 Cross-Pollination | 20-30s |
| Synthesis | 15-30s |
| **Total** | **2-3 minutes** |
