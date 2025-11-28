# Deep Research System Flowchart

```mermaid
flowchart TD
    %% Entry Point
    User([User enters query in chat bar<br/>+ clicks Deep Research button]) --> API

    %% API Layer
    API["/chat/completions"<br/>use_deep_research=true] --> Route{Route Check}
    Route -->|use_deep_research| Orch[DeepResearchOrchestrator]

    %% Phase 1
    Orch --> P1[Phase 1: ANALYZING<br/>5-10 seconds]
    P1 --> Memory{Memory<br/>enabled?}
    Memory -->|Yes| GetMem[Get memory context<br/>- Past research<br/>- User preferences<br/>- Related facts]
    Memory -->|No| Clarify
    GetMem --> Clarify[LLM: Clarify query<br/>Grok 4.1 Fast]
    Clarify --> P1Done[/SSE: phase_change/]

    %% Phase 2
    P1Done --> P2[Phase 2: DISCOVERING<br/>5-10 seconds]
    P2 --> Landscape[Firecrawl: Search landscape<br/>3 exploratory queries]
    Landscape --> Identify[LLM: Identify 3-5 perspectives<br/>- Academic<br/>- Industry<br/>- Technical<br/>- Historical<br/>- User/Consumer]
    Identify --> P2Events[/SSE: perspective_discovered x3-5/]

    %% Phase 3
    P2Events --> P3[Phase 3: PLANNING<br/>2-5 seconds]
    P3 --> Outline[LLM: Generate report outline]
    Outline --> Tasks[Create SubagentTasks<br/>one per perspective]
    Tasks --> P3Done[/SSE: phase_change/]

    %% Phase 4 - Parallel Execution
    P3Done --> P4[Phase 4: RESEARCHING<br/>30-120 seconds]
    P4 --> Parallel

    subgraph Parallel[Parallel Subagent Execution]
        direction TB
        SA1[Subagent 1<br/>Perspective A]
        SA2[Subagent 2<br/>Perspective B]
        SA3[Subagent 3<br/>Perspective C]
        SA4[Subagent 4<br/>Perspective D]
        SA5[Subagent 5<br/>Perspective E]
    end

    %% Subagent Detail
    subgraph SubagentLoop[Each Subagent Loop]
        direction TB
        SL1[Generate 3 search queries] --> SL2[Execute searches<br/>Firecrawl + Hybrid Sources]
        SL2 --> SL3[/SSE: source_found/]
        SL3 --> SL4[LLM: Extract findings]
        SL4 --> SL5[/SSE: fact_extracted/]
        SL5 --> SL6{Coverage<br/>≥70%?}
        SL6 -->|No & iterations < 5| SL7[Identify gaps]
        SL7 --> SL1
        SL6 -->|Yes or max iterations| SL8[/SSE: subagent_complete/]
    end

    SA1 --> SubagentLoop
    SA2 --> SubagentLoop
    SA3 --> SubagentLoop
    SA4 --> SubagentLoop
    SA5 --> SubagentLoop

    %% Aggregation
    SubagentLoop --> Aggregate[Aggregate all results<br/>- Sources: 30-75<br/>- Findings: 15-50<br/>- Entities for knowledge graph]

    %% Phase 5
    Aggregate --> P5[Phase 5: SYNTHESIZING<br/>15-30 seconds]
    P5 --> Gaps[Identify coverage gaps]
    Gaps --> GapEvent[/SSE: gap_identified/]

    %% Phase 6
    GapEvent --> P6[Phase 6: WRITING<br/>10-20 seconds]
    P6 --> Report[LLM: Generate report<br/>- Executive Summary<br/>- Findings by section<br/>- Recommendations<br/>~2000 tokens]
    Report --> ReportEvent[/SSE: report_section/]

    %% Phase 7
    ReportEvent --> P7[Phase 7: CITING<br/>5-10 seconds]
    P7 --> Verify[LLM: Extract claims<br/>Match to sources<br/>Jaccard similarity]
    Verify --> SaveMem{Memory<br/>enabled?}
    SaveMem -->|Yes| StoreMem[Save to memory<br/>- Episodic: session summary<br/>- Semantic: key findings<br/>- Procedural: patterns]
    SaveMem -->|No| Complete
    StoreMem --> Complete

    %% Completion
    Complete[/SSE: complete<br/>+ full report/] --> Frontend

    %% Frontend Display
    Frontend[Frontend receives events] --> Display

    subgraph Display[UI Updates]
        D1[Progress bar updates]
        D2[Perspective cards appear]
        D3[Sources feed populates]
        D4[Facts list grows]
        D5[Final report renders]
    end

    %% Styling
    classDef phase fill:#1a365d,stroke:#3182ce,color:#fff
    classDef sse fill:#744210,stroke:#d69e2e,color:#fff
    classDef llm fill:#22543d,stroke:#48bb78,color:#fff
    classDef search fill:#553c9a,stroke:#9f7aea,color:#fff
    classDef decision fill:#742a2a,stroke:#fc8181,color:#fff

    class P1,P2,P3,P4,P5,P6,P7 phase
    class P1Done,P2Events,P3Done,SL3,SL5,SL8,GapEvent,ReportEvent,Complete sse
    class Clarify,Identify,Outline,SL4,Report,Verify llm
    class Landscape,SL2 search
    class Memory,SL6,SaveMem decision
```

## Simplified View

```mermaid
flowchart LR
    A[User Query] --> B[Clarify Query]
    B --> C[Discover 3-5<br/>Perspectives]
    C --> D[Plan Research]
    D --> E[Run 3-5 Subagents<br/>in Parallel]
    E --> F[Synthesize<br/>Findings]
    F --> G[Write Report]
    G --> H[Verify Citations]
    H --> I[Return Report<br/>to User]

    style A fill:#4a5568
    style E fill:#2d3748,stroke:#68d391,stroke-width:3px
    style I fill:#4a5568
```

## Timing Breakdown

```mermaid
gantt
    title Deep Research Timeline (~90-180 seconds total)
    dateFormat ss
    axisFormat %S

    section Phase 1
    Query Analysis     :p1, 00, 10s

    section Phase 2
    Perspective Discovery :p2, after p1, 10s

    section Phase 3
    Planning           :p3, after p2, 5s

    section Phase 4
    Parallel Research  :p4, after p3, 90s

    section Phase 5
    Synthesis          :p5, after p4, 20s

    section Phase 6
    Report Writing     :p6, after p5, 15s

    section Phase 7
    Citations          :p7, after p6, 10s
```
