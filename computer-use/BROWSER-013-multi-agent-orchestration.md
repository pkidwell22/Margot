# BROWSER-013: Multi-Agent Orchestration for Complex Tasks

**Priority**: Low (Research/Future)  
**Branch**: TBD  
**Estimated Effort**: Research phase, then TBD  
**Dependencies**: BROWSER-010, BROWSER-011, BROWSER-012

---

## Summary

Explore using multiple specialized agents to handle complex browser tasks, similar to how Margot uses subagents (Freya for coding, Deep Research for research). This could improve quality and reliability for multi-step workflows.

---

## Problem Statement

Current single-agent limitations:
1. **Context overload**: Long tasks accumulate context, degrading performance
2. **Skill switching**: Agent must handle navigation, form filling, data extraction all at once
3. **Error recovery**: One agent tries to recover from its own mistakes
4. **Parallelization**: Single agent can't work on multiple things simultaneously

---

## Proposed Architecture

### Specialized Browser Agents

```
┌─────────────────────────────────────────────────────────────────────┐
│                      Browser Coordinator Agent                       │
│                     (Task decomposition & routing)                   │
└───────────────┬─────────────────┬─────────────────┬─────────────────┘
                │                 │                 │
                ▼                 ▼                 ▼
┌───────────────────┐ ┌───────────────────┐ ┌───────────────────┐
│  Navigator Agent  │ │  Form Filler Agent│ │  Extractor Agent  │
│                   │ │                   │ │                   │
│  - URL navigation │ │  - Input fields   │ │  - Data scraping  │
│  - Page detection │ │  - Dropdowns      │ │  - Structure data │
│  - Tab management │ │  - File uploads   │ │  - Parse tables   │
│  - Login handling │ │  - Multi-page     │ │  - Extract text   │
└───────────────────┘ └───────────────────┘ └───────────────────┘
                │                 │                 │
                └────────────────┴─────────────────┘
                                 │
                                 ▼
                    ┌───────────────────────┐
                    │   Shared Browser      │
                    │   (Single Playwright) │
                    └───────────────────────┘
```

### Agent Roles

#### 1. Coordinator Agent
- Receives high-level task
- Decomposes into sub-tasks
- Routes to specialized agents
- Aggregates results
- Handles failures/retries

#### 2. Navigator Agent
- Specializes in page navigation
- Handles login flows
- Manages tabs/windows
- Detects page states
- Optimized prompt for navigation patterns

#### 3. Form Filler Agent
- Specializes in form interaction
- Understands input types
- Handles multi-page forms
- File upload expertise
- Validation error handling

#### 4. Data Extractor Agent
- Specializes in data extraction
- Parses structured content
- Extracts from tables/lists
- Handles pagination
- Outputs clean data structures

---

## Use Cases

### Use Case 1: LinkedIn Job Application

```
Coordinator receives: "Apply to 10 AI jobs on LinkedIn"

Coordinator decomposes:
├─ Navigator: "Go to LinkedIn jobs, search 'AI engineer'"
├─ Extractor: "List first 10 Easy Apply jobs"
├─ FOR each job:
│   ├─ Navigator: "Open job {id} details"
│   ├─ Extractor: "Extract job requirements"
│   ├─ Form Filler: "Complete Easy Apply form"
│   └─ Coordinator: Log result, next job
└─ Coordinator: Return summary
```

### Use Case 2: PageSpeed Insights Batch

```
Coordinator receives: "Analyze 5 URLs and create report"

Coordinator decomposes:
├─ FOR each URL:
│   ├─ Navigator: "Go to PSI, enter {url}"
│   ├─ Navigator: "Wait for analysis complete"
│   └─ Extractor: "Extract scores and opportunities"
├─ Form Filler: "Update spreadsheet with results"
└─ Coordinator: Return summary
```

### Use Case 3: Research Task

```
Coordinator receives: "Find pricing for top 5 competitors"

Coordinator decomposes:
├─ Navigator: "Search for '{competitor 1}'"
├─ Navigator: "Navigate to pricing page"
├─ Extractor: "Extract pricing tiers"
├─ (repeat for each competitor)
├─ Form Filler: "Create comparison spreadsheet"
└─ Coordinator: Return analysis
```

---

## Benefits

| Benefit | Description |
|---------|-------------|
| **Smaller context windows** | Each agent only sees relevant info |
| **Specialized prompts** | Navigator prompt optimized for navigation |
| **Better error isolation** | Extractor fail doesn't break Navigator |
| **Easier debugging** | Clear responsibility boundaries |
| **Potential parallelism** | Multiple extractors on different tabs |
| **Quality improvement** | Each agent excels at one thing |

---

## Challenges

| Challenge | Mitigation |
|-----------|------------|
| **State synchronization** | Shared browser state object |
| **Handoff complexity** | Clear interface contracts |
| **Increased latency** | Parallel execution where possible |
| **Debugging complexity** | Comprehensive logging per agent |
| **Cost (more LLM calls)** | Use smaller/faster models for simple agents |

---

## Implementation Approach

### Phase 1: Research (This Ticket)
- Analyze current single-agent bottlenecks
- Identify tasks that would benefit most
- Prototype coordinator + one specialized agent

### Phase 2: Navigator Agent
- Extract navigation logic from current agent
- Optimize prompt for navigation patterns
- Test on standalone navigation tasks

### Phase 3: Form Filler Agent
- Extract form-filling logic
- Add specialized form understanding
- Test on Easy Apply, contact forms

### Phase 4: Extractor Agent
- Build data extraction specialist
- Table parsing, list extraction
- Structured output formats

### Phase 5: Full Integration
- Coordinator orchestration
- Inter-agent communication
- Error handling and recovery

---

## Technical Considerations

### Shared State

```python
class BrowserState:
    """Shared state between agents."""
    
    def __init__(self):
        self.current_url: str = ""
        self.page_type: str = ""  # "login", "form", "results", etc.
        self.active_modal: bool = False
        self.extracted_data: Dict = {}
        self.completed_actions: List[str] = []
        self.errors: List[str] = []
    
    def to_context(self) -> str:
        """Format state for agent prompt."""
        return f"""
Current URL: {self.current_url}
Page type: {self.page_type}
Modal open: {self.active_modal}
Actions completed: {len(self.completed_actions)}
"""
```

### Agent Interface

```python
class BrowserSubAgent(ABC):
    """Base class for specialized browser agents."""
    
    @abstractmethod
    async def can_handle(self, task: str, state: BrowserState) -> bool:
        """Check if this agent can handle the task."""
        pass
    
    @abstractmethod
    async def execute(
        self, 
        task: str, 
        state: BrowserState,
        playwright: PlaywrightMCPClient
    ) -> AgentResult:
        """Execute the task."""
        pass
```

### Model Selection

```python
AGENT_MODELS = {
    "coordinator": "x-ai/grok-4.1-fast",  # Complex reasoning
    "navigator": "grok-4.1-mini",          # Simpler, faster
    "form_filler": "grok-4.1-mini",        # Simpler, faster
    "extractor": "x-ai/grok-4.1-fast",     # Needs good parsing
}
```

---

## Metrics to Track

| Metric | Description |
|--------|-------------|
| Task completion rate | % of tasks fully completed |
| Steps per task | How many agent calls needed |
| Time per task | End-to-end latency |
| Error rate per agent | Which agent fails most |
| Cost per task | LLM API costs |
| Quality score | Human rating of outputs |

---

## Research Questions

1. **How much context reduction?** Measure context window usage single vs. multi-agent
2. **Quality improvement?** Compare output quality on same tasks
3. **Latency impact?** Is coordination overhead worth the benefits?
4. **Cost efficiency?** Multiple small calls vs. fewer large calls
5. **Failure modes?** What new failure patterns emerge?

---

## Next Steps

1. [ ] Analyze current agent logs for bottleneck patterns
2. [ ] Identify 2-3 tasks that would benefit most
3. [ ] Prototype Navigator agent standalone
4. [ ] Measure quality/latency/cost differences
5. [ ] Decision: Proceed with full implementation or optimize single agent

---

## References

- Margot's subagent architecture (Freya, Deep Research)
- OpenAI's "Practices for Governing Agentic AI Systems"
- LangChain multi-agent patterns
- AutoGPT task decomposition approach
