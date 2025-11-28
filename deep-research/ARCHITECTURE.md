# Deep Research Architecture

## System Overview

```mermaid
flowchart TB
    subgraph Frontend["Frontend (React)"]
        ChatBar[Chat Bar Input]
        ResearchBtn[Deep Research Button]
        Dashboard[DeepResearchDashboard]
        Progress[PhaseProgress]
        Cards[PerspectiveCards]
        Sources[SourcesFeed]
        Facts[FactsList]
        Report[ResearchReport]
    end

    subgraph API["API Layer"]
        ChatEndpoint["/chat/completions<br/>use_deep_research=true"]
        ResearchEndpoint["/api/research/start"]
    end

    subgraph Orchestrator["DeepResearchOrchestrator"]
        direction TB
        Phase1[Phase 1: Query Analysis]
        Phase2[Phase 2: Perspective Discovery]
        Phase3[Phase 3: Research Planning]
        Phase4[Phase 4: Parallel Research]
        Phase5[Phase 5: Synthesis]
        Phase6[Phase 6: Report Writing]
        Phase7[Phase 7: Citation Verification]
    end

    subgraph Services["Core Services"]
        PerspectiveService[PerspectiveDiscoveryService]
        Subagents[ResearchSubagents x3-5]
        SynthesisService[SynthesisService]
        CitationAgent[CitationAgent]
        MemoryInt[ResearchMemoryIntegration]
        HybridSrc[HybridSourceProvider]
    end

    subgraph External["External Services"]
        LLM[LLMService<br/>Grok 4.1 Fast]
        Firecrawl[FirecrawlService<br/>Web Search]
        GCloud[Google Cloud MCP<br/>Drive/Gmail/GA4]
        Memory[Memory System<br/>Semantic/Episodic/Procedural]
    end

    %% Frontend Flow
    ChatBar --> ResearchBtn
    ResearchBtn --> ChatEndpoint
    ChatEndpoint --> Orchestrator
    ResearchEndpoint --> Orchestrator

    %% SSE Events back to Frontend
    Orchestrator -.->|SSE Events| Dashboard
    Dashboard --> Progress
    Dashboard --> Cards
    Dashboard --> Sources
    Dashboard --> Facts
    Dashboard --> Report

    %% Orchestrator Internal Flow
    Phase1 --> Phase2
    Phase2 --> Phase3
    Phase3 --> Phase4
    Phase4 --> Phase5
    Phase5 --> Phase6
    Phase6 --> Phase7

    %% Service Connections
    Phase1 --> LLM
    Phase2 --> PerspectiveService
    PerspectiveService --> LLM
    PerspectiveService --> Firecrawl
    Phase3 --> LLM
    Phase4 --> Subagents
    Subagents --> LLM
    Subagents --> HybridSrc
    HybridSrc --> Firecrawl
    HybridSrc --> GCloud
    Phase5 --> SynthesisService
    SynthesisService --> LLM
    Phase6 --> LLM
    Phase7 --> CitationAgent
    CitationAgent --> LLM

    %% Memory Integration
    MemoryInt --> Memory
    Phase1 -.->|Get Context| MemoryInt
    Phase7 -.->|Save Session| MemoryInt
```

## Research Pipeline Detail

```mermaid
sequenceDiagram
    participant U as User
    participant C as Chat API
    participant O as Orchestrator
    participant P as PerspectiveService
    participant S as Subagents (x3-5)
    participant L as LLMService
    participant F as Firecrawl
    participant M as Memory

    U->>C: POST /chat/completions<br/>{use_deep_research: true}
    C->>O: research(query)

    rect rgb(40, 40, 60)
        Note over O: Phase 1: Query Analysis (5-10s)
        O->>M: get_research_context()
        M-->>O: memory context
        O->>L: clarify_query()
        L-->>O: clarified query
        O-->>U: SSE: phase_change
    end

    rect rgb(40, 60, 40)
        Note over O,P: Phase 2: Perspective Discovery (5-10s)
        O->>P: discover_perspectives()
        P->>F: landscape search
        F-->>P: search results
        P->>L: identify perspectives
        L-->>P: 3-5 perspectives
        loop Each Perspective
            O-->>U: SSE: perspective_discovered
        end
    end

    rect rgb(60, 40, 40)
        Note over O: Phase 3: Planning (2-5s)
        O->>L: generate_outline()
        L-->>O: report outline
        O-->>U: SSE: phase_change
    end

    rect rgb(60, 60, 40)
        Note over O,S: Phase 4: Parallel Research (30-120s)
        par Subagent 1
            S->>F: search queries
            F-->>S: results
            S->>L: extract findings
            S-->>O: findings + sources
        and Subagent 2
            S->>F: search queries
            F-->>S: results
            S->>L: extract findings
            S-->>O: findings + sources
        and Subagent 3
            S->>F: search queries
            F-->>S: results
            S->>L: extract findings
            S-->>O: findings + sources
        end
        loop Each Event
            O-->>U: SSE: source_found / fact_extracted
        end
    end

    rect rgb(40, 60, 60)
        Note over O: Phase 5-6: Synthesis & Writing (25-50s)
        O->>L: synthesize findings
        O->>L: write report
        L-->>O: final report
        O-->>U: SSE: report_section
    end

    rect rgb(60, 40, 60)
        Note over O: Phase 7: Citations (5-10s)
        O->>L: verify citations
        O->>M: save_research_session()
        O-->>U: SSE: complete + report
    end
```

## Subagent Research Loop

```mermaid
flowchart LR
    subgraph Subagent["ResearchSubagent (per perspective)"]
        direction TB
        Start([Start]) --> GenQ[Generate Queries]
        GenQ --> Search[Execute Searches]
        Search --> Eval[Evaluate Results]
        Eval --> Extract[Extract Findings]
        Extract --> Coverage{Coverage<br/>≥ 70%?}
        Coverage -->|No| Gap[Identify Gaps]
        Gap --> GenQ
        Coverage -->|Yes| Done([Complete])

        MaxIter{Max Iterations?}
        Gap --> MaxIter
        MaxIter -->|Yes| Done
        MaxIter -->|No| GenQ
    end

    subgraph Events["SSE Events"]
        E1[subagent_started]
        E2[source_found]
        E3[fact_extracted]
        E4[subagent_update]
        E5[subagent_complete]
    end

    Start -.-> E1
    Search -.-> E2
    Extract -.-> E3
    Coverage -.-> E4
    Done -.-> E5
```

## Hybrid Source Integration

```mermaid
flowchart TB
    subgraph Query["Research Query"]
        Q[User Query]
    end

    subgraph Sources["HybridSourceProvider"]
        direction LR
        Web[Web Search<br/>Firecrawl]
        Drive[Google Drive<br/>Documents]
        Gmail[Gmail<br/>Emails]
        GA4[GA4 Analytics<br/>Data]
    end

    subgraph Routing["Source Selection"]
        R{Perspective<br/>Type?}
    end

    Q --> R
    R -->|Always| Web
    R -->|Technical/Academic| Drive
    R -->|Industry/User| Gmail
    R -->|Industry/Economic| GA4

    subgraph Aggregation["Result Aggregation"]
        Agg[Merge & Dedupe<br/>Sources]
    end

    Web --> Agg
    Drive --> Agg
    Gmail --> Agg
    GA4 --> Agg
```

## Memory Integration Flow

```mermaid
flowchart TB
    subgraph Before["Before Research"]
        Q[Query] --> GetCtx[get_research_context]
        GetCtx --> Sem[Semantic Memory<br/>Related facts & preferences]
        GetCtx --> Epi[Episodic Memory<br/>Past research sessions]
        GetCtx --> Pro[Procedural Memory<br/>Successful patterns]
        Sem --> Ctx[Memory Context]
        Epi --> Ctx
        Pro --> Ctx
        Ctx --> Prompt[Inject into prompts]
    end

    subgraph After["After Research"]
        Results[Research Results] --> Save[save_research_session]
        Save --> NewEpi[Create Episodic<br/>Research summary]
        Save --> NewSem[Store Semantic<br/>High-confidence findings]
        Save --> NewPro[Save Procedural<br/>Successful patterns]
    end
```

## SSE Event Types

```mermaid
flowchart LR
    subgraph Events["Research Events (SSE)"]
        direction TB
        PC[phase_change]
        PD[perspective_discovered]
        SS[subagent_started]
        SU[subagent_update]
        SC[subagent_complete]
        SF[source_found]
        FE[fact_extracted]
        GI[gap_identified]
        RS[report_section]
        CA[citation_added]
        ER[error]
        CO[complete]
    end

    subgraph Frontend["Frontend Handlers"]
        Progress[Update Progress Bar]
        Cards[Add Perspective Card]
        Feed[Add to Sources Feed]
        Facts[Add to Facts List]
        Report[Display Report]
        Error[Show Error]
    end

    PC --> Progress
    PD --> Cards
    SS --> Cards
    SU --> Cards
    SC --> Cards
    SF --> Feed
    FE --> Facts
    GI --> Progress
    RS --> Report
    CA --> Report
    ER --> Error
    CO --> Report
```

## Model Configuration

| Phase | Current Model | Purpose | Tokens |
|-------|--------------|---------|--------|
| Query Clarification | Grok 4.1 Fast | Expand ambiguous queries | ~200 |
| Perspective Discovery | Grok 4.1 Fast | Identify research angles | ~500 |
| Query Generation | Grok 4.1 Fast | Create search queries | ~300 |
| Finding Extraction | Grok 4.1 Fast | Extract key facts | ~500 |
| Report Synthesis | Grok 4.1 Fast | Write final report | ~2000 |
| Citation Verification | Grok 4.1 Fast | Match claims to sources | ~300 |

## File Structure

```
app/
├── models/
│   └── research.py                 # Pydantic models, enums, state machine
├── routers/
│   ├── chat.py                     # /chat/completions (use_deep_research)
│   └── research.py                 # /api/research/start (standalone)
└── services/
    └── deep_research/
        ├── __init__.py             # Module exports
        ├── orchestrator.py         # Main pipeline coordinator
        ├── perspective.py          # Perspective discovery
        ├── subagent.py             # Individual research agents
        ├── synthesis.py            # Report synthesis
        ├── citation.py             # Citation verification
        ├── memory_integration.py   # Memory system integration
        └── hybrid_sources.py       # Multi-source search

margot-ui/src/
├── hooks/
│   └── useDeepResearch.ts          # SSE stream management
└── components/
    └── research/
        ├── DeepResearchDashboard.tsx
        ├── PhaseProgress.tsx
        ├── PerspectiveCard.tsx
        ├── SourcesFeed.tsx
        ├── FactsList.tsx
        ├── ResearchReport.tsx
        └── DeepResearch.css
```
