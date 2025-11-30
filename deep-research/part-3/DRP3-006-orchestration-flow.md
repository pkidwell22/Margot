# DRP3-006: Orchestration Flow & State Management

## Overview

Implement the main orchestration flow that coordinates the entire deep research process, including multi-turn conversation for qualifying questions, state tracking through all phases, and prompt switching between Margot's orchestrator and normal modes.

## Motivation

Deep Research Part 3 has multiple phases that must be coordinated:
1. Qualifying questions (if needed)
2. Angle generation
3. Round 1 parallel research
4. Summary extraction
5. Round 2 cross-pollination
6. Final synthesis

This ticket implements the orchestrator that manages this flow and maintains state.

## Requirements

### 1. Research State Machine

```python
from enum import Enum
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel

class ResearchPhase(str, Enum):
    """Phases of the deep research process."""
    INITIATED = "initiated"
    QUALIFYING = "qualifying"           # Asking clarifying questions
    ANGLES_GENERATED = "angles_generated"
    ROUND_1_RUNNING = "round_1_running"
    ROUND_1_COMPLETE = "round_1_complete"
    ROUND_2_RUNNING = "round_2_running"
    ROUND_2_COMPLETE = "round_2_complete"
    SYNTHESIZING = "synthesizing"
    COMPLETE = "complete"
    FAILED = "failed"


class ResearchState(BaseModel):
    """
    Complete state of a deep research session.
    Persisted for multi-turn conversation support.
    """
    # Identity
    research_id: str
    user_id: str
    conversation_id: str
    
    # Query
    original_query: str
    clarifications: Dict[str, Any] = {}
    
    # Phase tracking
    current_phase: ResearchPhase = ResearchPhase.INITIATED
    phase_history: List[Dict[str, Any]] = []  # [{phase, started_at, completed_at}]
    
    # Qualifying questions
    questions_asked: List[str] = []
    answers_received: Dict[str, str] = {}
    
    # Angles
    angles: List[AngleAssignment] = []
    
    # Agent assignments
    agent_assignments: Dict[int, str] = {}  # agent_id -> model
    
    # Round 1 results
    round_1_reports: List[ResearchReport] = []
    round_1_start_time: Optional[datetime] = None
    round_1_end_time: Optional[datetime] = None
    
    # Round 2 results
    round_2_summaries: Dict[int, AgentSummary] = {}
    round_2_results: List[CrossReferenceResult] = []
    round_2_start_time: Optional[datetime] = None
    round_2_end_time: Optional[datetime] = None
    
    # Final output
    final_reports: List[ResearchReport] = []  # Merged with Round 2
    synthesis: Optional[str] = None
    
    # Timing
    created_at: datetime = datetime.now()
    updated_at: datetime = datetime.now()
    completed_at: Optional[datetime] = None
    
    # Error tracking
    errors: List[Dict[str, Any]] = []
    
    def transition_to(self, new_phase: ResearchPhase):
        """Record phase transition."""
        now = datetime.now()
        
        # Close current phase
        if self.phase_history:
            self.phase_history[-1]["completed_at"] = now.isoformat()
        
        # Start new phase
        self.phase_history.append({
            "phase": new_phase.value,
            "started_at": now.isoformat(),
            "completed_at": None
        })
        
        self.current_phase = new_phase
        self.updated_at = now
    
    def add_error(self, phase: str, error: str, details: Optional[Dict] = None):
        """Record an error."""
        self.errors.append({
            "phase": phase,
            "error": error,
            "details": details or {},
            "timestamp": datetime.now().isoformat()
        })
    
    def get_elapsed_time(self) -> float:
        """Get total elapsed time in seconds."""
        end = self.completed_at or datetime.now()
        return (end - self.created_at).total_seconds()
```

### 2. Research Orchestrator

```python
class DeepResearchOrchestrator:
    """
    Main orchestrator for deep research process.
    Manages state, coordinates agents, handles multi-turn conversation.
    """
    
    def __init__(
        self,
        config: DeepResearchConfig,
        llm_service: LLMService,
        agent_factory: ResearcherAgentFactory,
        tool_filter: ReadOnlyToolFilter
    ):
        self.config = config
        self.llm = llm_service
        self.agent_factory = agent_factory
        self.tool_filter = tool_filter
        
        # State storage (in-memory for now, could be Redis/DB)
        self.active_research: Dict[str, ResearchState] = {}
        
        # Prompt manager
        self.prompt_manager = PromptManager()
    
    async def start_research(
        self,
        query: str,
        user_id: str,
        conversation_id: str
    ) -> ResearchStartResult:
        """
        Start a new deep research session.
        
        Returns either:
        - Qualifying questions to ask
        - OR angles generated and research starting
        """
        # Create research state
        research_id = str(uuid.uuid4())
        state = ResearchState(
            research_id=research_id,
            user_id=user_id,
            conversation_id=conversation_id,
            original_query=query
        )
        self.active_research[research_id] = state
        
        # Switch to orchestrator prompt
        system_prompt = self.prompt_manager.get_prompt("deep_research_orchestrator")
        
        # Determine if clarifying questions needed
        needs_clarification = await self._check_needs_clarification(query, system_prompt)
        
        if needs_clarification:
            # Generate and return qualifying questions
            questions = await self._generate_qualifying_questions(query, system_prompt)
            state.transition_to(ResearchPhase.QUALIFYING)
            state.questions_asked = questions
            
            return ResearchStartResult(
                research_id=research_id,
                status="qualifying",
                questions=questions,
                message="I'd like to understand your research needs better."
            )
        else:
            # Generate angles and start research immediately
            return await self._generate_angles_and_start(state, query)
    
    async def continue_research(
        self,
        research_id: str,
        user_message: str
    ) -> ResearchContinueResult:
        """
        Continue research after user responds to qualifying questions.
        """
        state = self.active_research.get(research_id)
        if not state:
            raise ValueError(f"Research session {research_id} not found")
        
        if state.current_phase == ResearchPhase.QUALIFYING:
            # User is answering clarifying questions
            state.answers_received["response"] = user_message
            
            # Check if we need more clarification
            needs_more = await self._check_needs_more_clarification(state)
            
            if needs_more:
                more_questions = await self._generate_followup_questions(state)
                state.questions_asked.extend(more_questions)
                return ResearchContinueResult(
                    status="qualifying",
                    questions=more_questions
                )
            else:
                # Generate angles with clarification context
                return await self._generate_angles_and_start(state, state.original_query)
        else:
            raise ValueError(f"Cannot continue research in phase {state.current_phase}")
    
    async def _check_needs_clarification(self, query: str, system_prompt: str) -> bool:
        """
        Determine if query needs clarifying questions.
        """
        prompt = f"""
{system_prompt}

User query: "{query}"

Does this query need clarifying questions before research can begin?

Consider:
- Is the scope clear?
- Is the depth/level specified?
- Are there ambiguous terms?
- Could research go in very different directions based on interpretation?

Respond with JSON:
{{"needs_clarification": true/false, "reason": "brief explanation"}}
        """
        
        response = await self.llm.get_completion(
            model=self.config.orchestrator_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3
        )
        
        result = json.loads(response)
        return result["needs_clarification"]
    
    async def _generate_qualifying_questions(
        self,
        query: str,
        system_prompt: str
    ) -> List[str]:
        """
        Generate 2-3 clarifying questions.
        """
        prompt = f"""
{system_prompt}

User query: "{query}"

Generate 2-3 clarifying questions to better understand the user's research needs.
Focus on:
- Scope and depth
- Specific aspects of interest
- Context or purpose of the research

Output as JSON:
{{"questions": ["question1", "question2", "question3"]}}
        """
        
        response = await self.llm.get_completion(
            model=self.config.orchestrator_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.5
        )
        
        result = json.loads(response)
        return result["questions"][:3]  # Max 3 questions
    
    async def _generate_angles_and_start(
        self,
        state: ResearchState,
        query: str
    ) -> ResearchStartResult:
        """
        Generate 4 research angles and start research.
        """
        system_prompt = self.prompt_manager.get_prompt("deep_research_orchestrator")
        
        # Build context from clarifications
        clarification_context = ""
        if state.answers_received:
            clarification_context = f"""
User provided these clarifications:
Questions asked: {state.questions_asked}
User response: {state.answers_received.get("response", "")}
            """
        
        # Generate angles
        prompt = f"""
{system_prompt}

User query: "{query}"
{clarification_context}

Generate exactly 4 distinct research angles for this query.
Remember:
- Angles should be complementary, not overlapping
- Each angle should be independently researchable
- Together they should provide comprehensive coverage

Output as JSON:
{{
    "angles": [
        {{
            "angle_id": 1,
            "title": "Angle title (3-6 words)",
            "description": "2-3 sentence description",
            "key_questions": ["q1", "q2", "q3"],
            "suggested_search_types": ["academic", "news", "data"]
        }},
        // ... 3 more angles
    ],
    "reasoning": "Brief explanation of why these angles were chosen"
}}
        """
        
        response = await self.llm.get_completion(
            model=self.config.orchestrator_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
        
        result = json.loads(response)
        
        # Create angle assignments
        angles = [AngleAssignment(**a) for a in result["angles"]]
        state.angles = angles
        state.transition_to(ResearchPhase.ANGLES_GENERATED)
        
        # Assign agents to angles
        for i, angle in enumerate(angles):
            agent_config = RESEARCHER_MODELS[i + 1]
            angle.assigned_agent = agent_config["model"]
            state.agent_assignments[i + 1] = agent_config["model"]
        
        # Start research (non-blocking)
        asyncio.create_task(self._execute_research(state))
        
        return ResearchStartResult(
            research_id=state.research_id,
            status="started",
            angles=angles,
            reasoning=result["reasoning"],
            message=self._format_angles_message(angles)
        )
    
    async def _execute_research(self, state: ResearchState):
        """
        Execute the full research pipeline.
        Called asynchronously after angles are generated.
        """
        try:
            # Round 1: Parallel independent research
            state.transition_to(ResearchPhase.ROUND_1_RUNNING)
            state.round_1_start_time = datetime.now()
            
            await self._emit_event(state, "round1_started", {
                "angles": [a.title for a in state.angles]
            })
            
            round_1_reports = await self._execute_round_1(state)
            state.round_1_reports = round_1_reports
            state.round_1_end_time = datetime.now()
            state.transition_to(ResearchPhase.ROUND_1_COMPLETE)
            
            await self._emit_event(state, "round1_complete", {
                "reports_count": len(round_1_reports),
                "execution_time": (state.round_1_end_time - state.round_1_start_time).total_seconds()
            })
            
            # Round 2: Cross-pollination (if enabled)
            if self.config.round_2.enabled:
                state.transition_to(ResearchPhase.ROUND_2_RUNNING)
                state.round_2_start_time = datetime.now()
                
                await self._emit_event(state, "round2_started", {})
                
                round_2_results = await self._execute_round_2(state)
                state.round_2_results = round_2_results
                state.round_2_end_time = datetime.now()
                state.transition_to(ResearchPhase.ROUND_2_COMPLETE)
                
                # Merge Round 2 into reports
                merger = ReportMerger()
                for i, report in enumerate(state.round_1_reports):
                    r2_result = next(
                        (r for r in round_2_results if r.agent_id == report.agent_id),
                        None
                    )
                    if r2_result:
                        state.final_reports.append(merger.merge(report, r2_result))
                    else:
                        state.final_reports.append(report)
                
                await self._emit_event(state, "round2_complete", {
                    "total_connections": sum(len(r.connections) for r in round_2_results),
                    "execution_time": (state.round_2_end_time - state.round_2_start_time).total_seconds()
                })
            else:
                state.final_reports = state.round_1_reports
            
            # Final synthesis
            state.transition_to(ResearchPhase.SYNTHESIZING)
            await self._emit_event(state, "synthesizing", {})
            
            synthesis = await self._generate_synthesis(state)
            state.synthesis = synthesis
            
            # Complete
            state.transition_to(ResearchPhase.COMPLETE)
            state.completed_at = datetime.now()
            
            await self._emit_event(state, "complete", {
                "total_time": state.get_elapsed_time(),
                "total_sources": sum(len(r.sources) for r in state.final_reports),
                "total_findings": sum(len(r.findings) for r in state.final_reports)
            })
            
        except Exception as e:
            logger.error(f"Research failed: {e}", exc_info=True)
            state.add_error(state.current_phase.value, str(e))
            state.transition_to(ResearchPhase.FAILED)
            
            await self._emit_event(state, "error", {
                "phase": state.current_phase.value,
                "error": str(e)
            })
    
    async def _execute_round_1(self, state: ResearchState) -> List[ResearchReport]:
        """
        Execute Round 1: Parallel independent research.
        """
        # Create agents
        agents = []
        for i, angle in enumerate(state.angles):
            agent = self.agent_factory.create_agent(
                agent_id=i + 1,
                model=state.agent_assignments[i + 1],
                angle=angle,
                tool_filter=self.tool_filter
            )
            agents.append(agent)
        
        # Execute in parallel
        tasks = [agent.research() for agent in agents]
        reports = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle failures
        valid_reports = []
        for i, report in enumerate(reports):
            if isinstance(report, Exception):
                logger.error(f"Agent {i+1} failed: {report}")
                state.add_error("round_1", f"Agent {i+1} failed: {report}")
                # Create placeholder report
                valid_reports.append(self._create_failed_report(agents[i], report))
            else:
                valid_reports.append(report)
        
        return valid_reports
    
    async def _execute_round_2(self, state: ResearchState) -> List[CrossReferenceResult]:
        """
        Execute Round 2: Cross-pollination.
        """
        extractor = SummaryExtractor()
        prompt_gen = CrossReferencePromptGenerator()
        executor = Round2Executor(extractor, prompt_gen, self.config.round_2)
        
        # Recreate agents for Round 2
        agents = []
        for i, angle in enumerate(state.angles):
            agent = self.agent_factory.create_agent(
                agent_id=i + 1,
                model=state.agent_assignments[i + 1],
                angle=angle,
                tool_filter=self.tool_filter
            )
            agents.append(agent)
        
        return await executor.execute(agents, state.round_1_reports)
    
    async def _generate_synthesis(self, state: ResearchState) -> str:
        """
        Generate final synthesis combining all agent reports.
        """
        # Switch to normal Margot prompt for synthesis
        system_prompt = self.prompt_manager.get_prompt("coordinator")
        
        reports_text = "\n\n---\n\n".join([
            r.to_markdown() for r in state.final_reports
        ])
        
        prompt = f"""
You are synthesizing findings from 4 independent researchers who investigated different angles of:

"{state.original_query}"

## Individual Research Reports

{reports_text}

## Your Task

Create a unified synthesis that:

1. **Consensus Points**: What do multiple researchers agree on?
2. **Key Disagreements**: Where do findings contradict or conflict?
3. **Cross-Cutting Insights**: What emerges from combining all perspectives?
4. **Confidence Assessment**: How confident should we be in the overall findings?
5. **Remaining Questions**: What still needs investigation?

Write a comprehensive synthesis (500-1000 words) that helps the user understand the complete picture.
        """
        
        return await self.llm.get_completion(
            model=self.config.orchestrator_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.5,
            max_tokens=2000
        )
    
    def _format_angles_message(self, angles: List[AngleAssignment]) -> str:
        """Format angles for display to user."""
        lines = ["I'll research this from 4 angles:\n"]
        for angle in angles:
            lines.append(f"**{angle.angle_id}. {angle.title}**")
            lines.append(f"{angle.description}")
            lines.append(f"Key questions: {', '.join(angle.key_questions[:3])}\n")
        lines.append("Starting research now. This will take approximately 2-3 minutes.")
        return "\n".join(lines)
    
    async def _emit_event(self, state: ResearchState, event_type: str, data: Dict):
        """Emit SSE event for progress tracking."""
        # This will be implemented with actual SSE in the router
        logger.info(f"Research {state.research_id}: {event_type} - {data}")
    
    def get_state(self, research_id: str) -> Optional[ResearchState]:
        """Get current state of a research session."""
        return self.active_research.get(research_id)
    
    def get_report(self, research_id: str) -> Optional[Dict]:
        """Get final report if research is complete."""
        state = self.active_research.get(research_id)
        if not state or state.current_phase != ResearchPhase.COMPLETE:
            return None
        
        return {
            "research_id": state.research_id,
            "query": state.original_query,
            "angles": [a.dict() for a in state.angles],
            "reports": [r.dict() for r in state.final_reports],
            "synthesis": state.synthesis,
            "timing": {
                "total_seconds": state.get_elapsed_time(),
                "round_1_seconds": (state.round_1_end_time - state.round_1_start_time).total_seconds() if state.round_1_end_time else None,
                "round_2_seconds": (state.round_2_end_time - state.round_2_start_time).total_seconds() if state.round_2_end_time else None,
            }
        }
```

### 3. Prompt Manager

```python
class PromptManager:
    """
    Manages prompt switching between normal and orchestrator modes.
    """
    
    PROMPTS = {
        "coordinator": "prompts/coordinator.txt",
        "deep_research_orchestrator": "prompts/deep_research_orchestrator.txt",
        "deep_research_agent": "prompts/deep_research_agent.txt",
    }
    
    def __init__(self, prompts_dir: str = "margot-backend/prompts"):
        self.prompts_dir = prompts_dir
        self._cache: Dict[str, str] = {}
    
    def get_prompt(self, name: str) -> str:
        """Get prompt by name, with caching."""
        if name not in self._cache:
            path = os.path.join(self.prompts_dir, f"{name}.txt")
            if not os.path.exists(path):
                # Fallback to PROMPTS mapping
                if name in self.PROMPTS:
                    path = self.PROMPTS[name]
            
            with open(path, "r") as f:
                self._cache[name] = f.read()
        
        return self._cache[name]
    
    def clear_cache(self):
        """Clear prompt cache (for hot reloading)."""
        self._cache.clear()
```

### 4. API Integration

```python
# In app/routers/chat.py

@router.post("/chat/completions")
async def chat_completions(request: ChatRequest):
    # Check if deep research mode
    if request.use_deep_research:
        return await handle_deep_research(request)
    
    # Normal chat flow
    ...

async def handle_deep_research(request: ChatRequest):
    """
    Handle deep research requests.
    """
    orchestrator = get_deep_research_orchestrator()
    
    # Check if continuing existing research
    if request.research_id:
        result = await orchestrator.continue_research(
            research_id=request.research_id,
            user_message=request.messages[-1]["content"]
        )
    else:
        result = await orchestrator.start_research(
            query=request.messages[-1]["content"],
            user_id=request.user_id,
            conversation_id=request.conversation_id
        )
    
    if result.status == "qualifying":
        # Return qualifying questions
        return JSONResponse({
            "type": "qualifying",
            "research_id": result.research_id,
            "questions": result.questions,
            "message": result.message
        })
    elif result.status == "started":
        # Return SSE stream for progress
        return StreamingResponse(
            stream_research_progress(result.research_id),
            media_type="text/event-stream"
        )

async def stream_research_progress(research_id: str):
    """
    Stream research progress via SSE.
    """
    orchestrator = get_deep_research_orchestrator()
    
    while True:
        state = orchestrator.get_state(research_id)
        if not state:
            yield f"data: {json.dumps({'type': 'error', 'error': 'Research not found'})}\n\n"
            break
        
        if state.current_phase == ResearchPhase.COMPLETE:
            report = orchestrator.get_report(research_id)
            yield f"data: {json.dumps({'type': 'complete', 'report': report})}\n\n"
            break
        
        if state.current_phase == ResearchPhase.FAILED:
            yield f"data: {json.dumps({'type': 'error', 'errors': state.errors})}\n\n"
            break
        
        # Emit current state
        yield f"data: {json.dumps({'type': 'progress', 'phase': state.current_phase.value})}\n\n"
        
        await asyncio.sleep(1)
```

## Files to Create/Modify

### New Files
- `margot-backend/app/services/deep_research/orchestrator.py`
- `margot-backend/app/services/deep_research/state.py`
- `margot-backend/app/services/deep_research/prompt_manager.py`

### Modified Files
- `margot-backend/app/routers/chat.py` (add deep research handling)
- `margot-backend/app/services/deep_research/config.py` (add orchestrator config)

## Acceptance Criteria

- [ ] Research state machine tracks all phases
- [ ] Qualifying questions generated when query is ambiguous
- [ ] Multi-turn conversation supported for clarifications
- [ ] Angles generated dynamically based on topic
- [ ] Round 1 and Round 2 execute in correct sequence
- [ ] Final synthesis produced
- [ ] SSE events emitted for progress tracking
- [ ] Prompt switching works correctly
- [ ] Graceful error handling and recovery

## Testing

```python
# Test 1: Ambiguous query triggers qualifying questions
result = await orchestrator.start_research("research AI", user_id, conv_id)
assert result.status == "qualifying"
assert len(result.questions) >= 2

# Test 2: Clear query starts immediately
result = await orchestrator.start_research(
    "What caused the 2008 financial crisis?",
    user_id, conv_id
)
assert result.status == "started"
assert len(result.angles) == 4

# Test 3: State tracking
state = orchestrator.get_state(result.research_id)
assert state.current_phase in [ResearchPhase.ANGLES_GENERATED, ResearchPhase.ROUND_1_RUNNING]

# Test 4: Full flow completion
await asyncio.sleep(180)  # Wait for research
state = orchestrator.get_state(result.research_id)
assert state.current_phase == ResearchPhase.COMPLETE
assert state.synthesis is not None
assert len(state.final_reports) == 4

# Test 5: Continue after qualifying
result1 = await orchestrator.start_research("research something", user_id, conv_id)
assert result1.status == "qualifying"

result2 = await orchestrator.continue_research(
    result1.research_id,
    "I want to focus on the technical aspects"
)
assert result2.status in ["qualifying", "started"]
```

## Effort Estimate

**2 hours**
- State machine: 30 minutes
- Orchestrator core: 45 minutes
- Prompt manager: 15 minutes
- API integration: 20 minutes
- Testing: 10 minutes

## Dependencies

- DRP3-001 (Orchestrator prompt)
- DRP3-002 (ResearcherAgent)
- DRP3-005 (Cross-pollination)

## Rollback Plan

If orchestration issues arise, can bypass to direct Round 1 execution without qualifying questions or dynamic angles.
