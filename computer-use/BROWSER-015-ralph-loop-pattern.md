# BROWSER-015: Ralph Wiggum Loop Pattern for Browser Automation

**Status:** 🔴 Not Started  
**Priority:** P1 - High  
**Effort:** 2-3 days  
**Dependencies:** BROWSER-003 ✅, BROWSER-005 ✅, BROWSER-007 ✅
**Branch:** TBD

---

## Summary

Implement the Ralph Wiggum loop pattern for browser automation - a technique that runs an agent in a loop until verifiable success criteria are met, with fresh context each iteration. This replaces context accumulation with the browser itself as the memory layer.

**Key insight:** Instead of accumulating step history in context (which degrades performance), each iteration gets only the current page state. The browser IS the memory - progress persists in the DOM, URL, and page content.

**Critical:** This implementation MUST integrate with existing reliability layers from BROWSER-007/008 (`ActionVerifier`, `LoopDetector`, `fallbacks.py`), not replace them.

---

## Problem Statement

Current Browser Agent accumulates context over long tasks:

```
Step 1: Navigate to LinkedIn ✓
Step 2: Search "AI engineer" ✓  
Step 3: Click Easy Apply filter ✗ (failed)
Step 4: Retry click ✓
Step 5: Open job #1 ✓
Step 6: Extract requirements ✓
Step 7: Start Easy Apply ✓
Step 8: Form fill - phone ✓
Step 9: Form fill - resume ✓
Step 10: Submit ✓
... (repeat for 9 more jobs)
```

After 10 job applications (~100 steps), context includes:
- 100 action histories
- Multiple DOM snapshots
- Failed attempts and retries
- Accumulated reasoning

**Result:** Model performance degrades, hallucinations increase, costs rise.

---

## Solution: Ralph Wiggum Loop Pattern

> "The technique is deterministically bad in an undeterministic world. It's better to fail predictably than succeed unpredictably."
> — Geoffrey Huntley

### Core Principles

1. **Loop until success** - Keep feeding the same task until verifiable completion
2. **Fresh context each iteration** - Don't accumulate; reset and let state persist elsewhere
3. **Browser as memory** - Context resets, but progress persists in the page state
4. **Machine-verifiable success** - Clear criteria: element exists, text appears, URL matches
5. **Leverage existing reliability** - Use ActionVerifier, LoopDetector, fallbacks from BROWSER-007

### Why This Works for Browser Automation

| Coding Ralph | Browser Ralph |
|--------------|---------------|
| State: git + files | State: DOM + page URL |
| Verify: tests pass | Verify: element exists / toast appears |
| Reset: fresh LLM context | Reset: fresh LLM context |
| Memory: read modified files | Memory: take fresh screenshot/snapshot |

---

## Architecture

### Single Ralph Loop

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         RALPH LOOP                                       │
│                                                                          │
│  Task: "Click the Easy Apply button"                                    │
│  Success: "Modal with form fields appears"                              │
│  Max iterations: 10                                                      │
│  Timeout: 300 seconds                                                    │
│                                                                          │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │ Iteration N:                                                     │    │
│  │                                                                  │    │
│  │  1. OBSERVE: Take fresh page snapshot (forget previous state)   │    │
│  │  2. VERIFY: Check if success criteria already met               │    │
│  │  3. DECIDE: What ONE action to take? (use ref IDs!)             │    │
│  │  4. EXECUTE: Perform action with ActionVerifier                 │    │
│  │  5. FALLBACK: If action failed, try fallback strategy           │    │
│  │  6. LOOP: Back to step 1 with fresh context                     │    │
│  └─────────────────────────────────────────────────────────────────┘    │
│                                                                          │
│  Exit when:                                                              │
│  • Success criteria verified ✓                                          │
│  • Max iterations reached ✗                                             │
│  • Timeout exceeded ✗                                                   │
│  • Agent declares cannot_complete (verified) ✗                          │
└─────────────────────────────────────────────────────────────────────────┘
```

### Nested Ralph Loops (Complex Tasks)

```
MARGOT: "Apply to 10 AI jobs on LinkedIn"
           │
           ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                    OUTER LOOP (Margot/Coordinator)                       │
│                                                                          │
│  Track: jobs_applied = 0, target = 10                                   │
│  fail_fast: true (stop all on required-loop failure)                    │
│                                                                          │
│  WHILE jobs_applied < target:                                           │
│    │                                                                     │
│    ├── RalphLoop("Find next Easy Apply job")                            │
│    │     success: "Job detail page with Easy Apply button visible"      │
│    │     max_iterations: 5, timeout: 60s                                │
│    │                                                                     │
│    ├── RalphLoop("Complete Easy Apply application")                     │
│    │     success: "'Application submitted' confirmation visible"        │
│    │     max_iterations: 15, timeout: 180s                              │
│    │     may call: Sonnet for cover letter (tool, not agent)            │
│    │                                                                     │
│    ├── RalphLoop("Return to job list")                                  │
│    │     success: "Job search results visible"                          │
│    │     max_iterations: 3, timeout: 30s                                │
│    │                                                                     │
│    └── jobs_applied += 1                                                │
│                                                                          │
│  RETURN: {applied: 10, summary: [...]}                                  │
└─────────────────────────────────────────────────────────────────────────┘
```

### Integration with Existing Reliability Layers

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         RALPH LOOP                                       │
│                                                                          │
│  Uses existing components from BROWSER-007/008:                         │
│                                                                          │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐         │
│  │ ActionVerifier  │  │  LoopDetector   │  │    Fallbacks    │         │
│  │                 │  │                 │  │                 │         │
│  │ • capture_state │  │ • detect loops  │  │ • get_fallback  │         │
│  │ • verify_action │  │ • force_complete│  │ • try_alternate │         │
│  │ • check_url     │  │ • track_steps   │  │ • Enter for btn │         │
│  └─────────────────┘  └─────────────────┘  └─────────────────┘         │
│                                                                          │
│  Ralph Loop WRAPS these, doesn't replace them!                          │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Implementation

### File Structure

```
margot-backend/app/services/browser_control/
├── ralph_loop.py          # NEW: Core Ralph Loop implementation
├── orchestrator.py        # NEW: Browser Orchestrator (manages multiple loops)
├── agent.py               # UPDATE: Use Ralph loops internally
├── verification.py        # EXISTING: ActionVerifier (reuse!)
├── loop_detector.py       # EXISTING: LoopDetector (reuse!)
├── fallbacks.py           # EXISTING: Fallback strategies (reuse!)
├── skills/                # EXISTING: Domain knowledge
└── tools.py               # UPDATE: Add specialized tool routing
```

### 1. Ralph Loop (`ralph_loop.py`)

```python
"""
Ralph Wiggum Loop Pattern for Browser Automation.

Core principle: Fresh context each iteration. The browser IS the memory.

IMPORTANT: This integrates with existing reliability layers from BROWSER-007:
- ActionVerifier: Verifies actions had expected effect
- LoopDetector: Detects repetitive patterns and forces progress
- Fallbacks: Provides alternative approaches when actions fail
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from typing import Optional, Callable, Any
from enum import Enum
from time import time

from app.mcp.playwright_client import PlaywrightClient
from app.services.llm_service import get_llm_client  # Use app's LLM wrapper
from .verification import ActionVerifier
from .loop_detector import LoopDetector
from .fallbacks import get_fallback_action

logger = logging.getLogger(__name__)


class LoopExitReason(Enum):
    SUCCESS = "success"
    MAX_ITERATIONS = "max_iterations"
    TIMEOUT = "timeout"
    CANNOT_COMPLETE = "cannot_complete"
    ERROR = "error"


@dataclass
class RalphResult:
    """Result of a Ralph loop execution."""
    success: bool
    exit_reason: LoopExitReason
    iterations: int
    elapsed_seconds: float
    final_message: str
    extracted_data: Optional[dict] = None


@dataclass
class LoopConfig:
    """Configuration for a Ralph loop."""
    task: str
    success_criteria: str
    max_iterations: int = 15
    timeout_seconds: int = 300
    model: str = "x-ai/grok-4.1-mini"  # Fast, cheap for iterations
    skill_context: Optional[str] = None
    use_fallbacks: bool = True  # Use existing fallback strategies
    verify_actions: bool = True  # Use existing ActionVerifier


class RalphLoop:
    """
    Ralph Wiggum Loop - iterate until success with fresh context.
    
    Each iteration:
    1. Take FRESH page snapshot (no history)
    2. Check if success criteria already met
    3. Decide ONE action based on current state + task
    4. Execute action WITH VERIFICATION (existing ActionVerifier)
    5. Apply FALLBACK if action failed (existing fallbacks.py)
    6. Repeat until success or limits reached
    
    Integrates with BROWSER-007 reliability layers - does NOT replace them.
    """
    
    def __init__(
        self,
        config: LoopConfig,
        playwright: PlaywrightClient
    ):
        self.config = config
        self.playwright = playwright
        self.iteration = 0
        self.start_time: Optional[float] = None
        
        # Use app's LLM wrapper (includes logging, retries, config)
        self.llm = get_llm_client()
        
        # Integrate existing reliability layers
        self.verifier = ActionVerifier(playwright) if config.verify_actions else None
        self.loop_detector = LoopDetector()
    
    async def run(
        self,
        on_iteration: Optional[Callable[[int, str], None]] = None
    ) -> RalphResult:
        """
        Execute the Ralph loop with timeout enforcement.
        
        Args:
            on_iteration: Optional callback(iteration_num, action_taken)
        """
        self.start_time = time()
        
        try:
            return await asyncio.wait_for(
                self._run_loop(on_iteration),
                timeout=self.config.timeout_seconds
            )
        except asyncio.TimeoutError:
            return RalphResult(
                success=False,
                exit_reason=LoopExitReason.TIMEOUT,
                iterations=self.iteration,
                elapsed_seconds=time() - self.start_time,
                final_message=f"Timeout after {self.config.timeout_seconds}s"
            )
    
    async def _run_loop(
        self,
        on_iteration: Optional[Callable]
    ) -> RalphResult:
        """Internal loop implementation."""
        
        while self.iteration < self.config.max_iterations:
            self.iteration += 1
            
            try:
                result = await self._execute_iteration(on_iteration)
                if result is not None:
                    result.elapsed_seconds = time() - self.start_time
                    return result
            except Exception as e:
                logger.error(f"[RALPH] Iteration {self.iteration} error: {e}")
                if "connection" in str(e).lower():
                    return RalphResult(
                        success=False,
                        exit_reason=LoopExitReason.ERROR,
                        iterations=self.iteration,
                        elapsed_seconds=time() - self.start_time,
                        final_message=f"Connection error: {e}"
                    )
            
            # Brief pause between iterations
            await asyncio.sleep(0.3)
        
        return RalphResult(
            success=False,
            exit_reason=LoopExitReason.MAX_ITERATIONS,
            iterations=self.iteration,
            elapsed_seconds=time() - self.start_time,
            final_message=f"Max iterations ({self.config.max_iterations}) reached"
        )
    
    async def _execute_iteration(
        self,
        on_iteration: Optional[Callable]
    ) -> Optional[RalphResult]:
        """Execute a single iteration. Returns RalphResult if loop should exit."""
        
        # 1. OBSERVE: Fresh page state (NO HISTORY)
        page_state = await self._get_fresh_state()
        
        # 2. VERIFY: Check if already successful
        if await self._check_success(page_state):
            return RalphResult(
                success=True,
                exit_reason=LoopExitReason.SUCCESS,
                iterations=self.iteration,
                elapsed_seconds=0,  # Will be set by caller
                final_message="Success criteria met"
            )
        
        # 3. DECIDE: What action to take (fresh reasoning, no history)
        decision = await self._decide_action(page_state)
        
        if on_iteration:
            on_iteration(self.iteration, decision.get("action", "unknown"))
        
        # 4. CHECK: Agent says done?
        if decision.get("complete"):
            # IMPORTANT: Re-verify the claim, don't blindly trust LLM
            if await self._check_success(page_state):
                return RalphResult(
                    success=True,
                    exit_reason=LoopExitReason.SUCCESS,
                    iterations=self.iteration,
                    elapsed_seconds=0,
                    final_message=decision.get("message", "Task complete"),
                    extracted_data=decision.get("data")
                )
            else:
                # LLM claimed complete but verification failed - continue
                logger.warning("[RALPH] LLM claimed complete but verification failed, continuing")
        
        # 5. CHECK: Agent says cannot complete?
        if decision.get("cannot_complete"):
            return RalphResult(
                success=False,
                exit_reason=LoopExitReason.CANNOT_COMPLETE,
                iterations=self.iteration,
                elapsed_seconds=0,
                final_message=decision.get("reason", "Cannot complete task")
            )
        
        # 6. EXECUTE: Perform the action with verification
        action = decision.get("action")
        params = decision.get("params", {})
        
        if action:
            await self._execute_with_verification(action, params)
        
        return None  # Continue loop
    
    async def _execute_with_verification(self, action: str, params: dict):
        """
        Execute action using existing ActionVerifier and fallbacks.
        
        This integrates BROWSER-007's reliability layers.
        
        API Notes (from existing code):
        - ActionVerifier.verify_action() returns dict: {"verified": bool, "assumed": bool, ...}
        - LoopDetector uses: record_action(action_dict, url, step_index) then check_for_loop()
        """
        # Capture state BEFORE action (existing pattern)
        before_state = None
        current_url = "unknown"
        if self.verifier:
            before_state = await self.verifier.capture_state()
            current_url = before_state.get("url", "unknown")
        
        # Build action dict for LoopDetector (matches existing API)
        action_dict = {"tool": action, "params": params}
        
        # Execute the action
        try:
            await self.playwright.call_tool(action, params)
        except Exception as e:
            logger.warning(f"[RALPH] Action {action} failed: {e}")
            
            # Try fallback if enabled
            if self.config.use_fallbacks:
                fallback = get_fallback_action(action, params)
                if fallback:
                    logger.info(f"[RALPH] Trying fallback: {fallback}")
                    try:
                        await self.playwright.call_tool(
                            fallback["action"], 
                            fallback["params"]
                        )
                    except Exception as e2:
                        logger.warning(f"[RALPH] Fallback also failed: {e2}")
            return
        
        # Record action for loop detection (existing API: record_action then check_for_loop)
        self.loop_detector.record_action(action_dict, current_url, self.iteration)
        
        # Verify action had expected effect
        if self.verifier and before_state:
            verified = await self.verifier.verify_action(action, params, before_state)
            
            # ActionVerifier returns dict with "verified" and "assumed" keys (not .success)
            if not verified.get("verified") and not verified.get("assumed"):
                logger.warning(f"[RALPH] Action not verified: {verified.get('details', 'unknown')}")
                
                # Check for loops using existing LoopDetector API
                loop_info = self.loop_detector.check_for_loop()
                if loop_info:
                    logger.warning(f"[RALPH] Loop detected: {loop_info.get('recommendation')}")
                    # Don't retry - next iteration will see current state
                
                # Try fallback if enabled and no loop detected
                elif self.config.use_fallbacks:
                    fallback = get_fallback_action(action, params)
                    if fallback:
                        logger.info(f"[RALPH] Trying fallback after verification failure")
                        try:
                            await self.playwright.call_tool(
                                fallback["action"],
                                fallback["params"]
                            )
                        except:
                            pass  # Next iteration will handle it
    
    async def _get_fresh_state(self) -> dict:
        """Get current page state. No history, just NOW.
        
        API Notes (from ActionVerifier._get_snapshot):
        - browser_snapshot returns: {"success": bool, "content": str}
        - browser_tab_list returns: {"success": bool, "content": str} with URLs in content
        """
        try:
            # Parallel capture for speed (from BROWSER-009)
            snapshot_task = self.playwright.call_tool("browser_snapshot", {})
            url_task = self._get_current_url()
            
            snapshot_result, url = await asyncio.gather(snapshot_task, url_task)
            
            # Extract content from response dict (matches existing ActionVerifier pattern)
            snapshot_content = ""
            if isinstance(snapshot_result, dict):
                if snapshot_result.get("success"):
                    snapshot_content = snapshot_result.get("content", "")
            elif isinstance(snapshot_result, str):
                snapshot_content = snapshot_result
            
            return {
                "url": url,
                "content": self._truncate_snapshot(snapshot_content),
                "iteration": self.iteration
            }
        except Exception as e:
            return {"error": str(e), "iteration": self.iteration}
    
    async def _check_success(self, page_state: dict) -> bool:
        """Machine-verify if success criteria are met."""
        prompt = f"""You are checking if success criteria are met.

CURRENT PAGE STATE:
URL: {page_state.get('url', 'unknown')}
Content: {page_state.get('content', 'error')}

SUCCESS CRITERIA: {self.config.success_criteria}

Is the success criteria DEFINITELY met based on what you see?
Respond with ONLY "YES" or "NO".
"""
        try:
            response = await self.llm.chat.completions.create(
                model=self.config.model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=10,
                temperature=0
            )
            return "YES" in response.choices[0].message.content.upper()
        except Exception as e:
            logger.error(f"[RALPH] Success check failed: {e}")
            return False
    
    async def _decide_action(self, page_state: dict) -> dict:
        """Decide what action to take. Fresh reasoning each time."""
        
        skill_section = ""
        if self.config.skill_context:
            skill_section = f"""

## DOMAIN KNOWLEDGE
{self.config.skill_context}
"""
        
        prompt = f"""You are a browser automation agent. Take ONE action to complete the task.

## TASK
{self.config.task}

## SUCCESS LOOKS LIKE
{self.config.success_criteria}

## CURRENT PAGE STATE
URL: {page_state.get('url', 'unknown')}

Content:
{page_state.get('content', 'error getting page')}
{skill_section}

## AVAILABLE ACTIONS
- browser_click: {{"element": "ref=<id>"}} - ALWAYS use ref IDs from snapshot!
- browser_type: {{"element": "ref=<id>", "text": "what to type"}}
- browser_navigate: {{"url": "https://..."}}
- browser_press_key: {{"key": "Enter"}}
- browser_select_option: {{"element": "ref=<id>", "value": "option"}}
- browser_scroll: {{"direction": "down", "amount": 500}}

## ELEMENT TARGETING (CRITICAL)

The page snapshot shows elements with ref IDs like: ref="e5", ref="a12"

You MUST use ref IDs when available:
✓ CORRECT: {{"element": "ref=e5"}}
✗ WRONG: {{"element": "Sign In button"}}

Only use text descriptions if the element has no ref ID in the snapshot.

## RESPONSE FORMAT (JSON only)

To take an action:
{{"action": "browser_click", "params": {{"element": "ref=e5"}}, "reasoning": "clicking sign in button"}}

If task is complete:
{{"complete": true, "message": "Successfully submitted form", "data": {{...optional extracted data...}}}}

If task cannot be completed:
{{"cannot_complete": true, "reason": "Login required but no credentials available"}}

Respond with JSON only. Take ONE action.
"""
        
        try:
            response = await self.llm.chat.completions.create(
                model=self.config.model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=500,
                temperature=0.1
            )
            
            return self._parse_json_response(response.choices[0].message.content)
            
        except Exception as e:
            logger.error(f"[RALPH] Decision failed: {e}")
            return {"cannot_complete": True, "reason": f"Decision error: {e}"}
    
    def _parse_json_response(self, content: str) -> dict:
        """
        Parse JSON response with fallback for models that don't support response_format.
        """
        # Try direct parse first
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass
        
        # Fallback: extract JSON from response (handles markdown code blocks, etc.)
        # Try to find JSON object
        match = re.search(r'\{[^{}]*\}', content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        
        # Try with nested braces
        match = re.search(r'\{.*\}', content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        
        logger.error(f"[RALPH] Could not parse JSON from: {content[:200]}")
        return {"cannot_complete": True, "reason": "Could not parse action response"}
    
    async def _get_current_url(self) -> str:
        """Get current page URL.
        
        API Note (from ActionVerifier._get_current_url):
        browser_tab_list returns {"success": bool, "content": str}
        URLs must be extracted from content string using regex.
        """
        try:
            result = await self.playwright.call_tool("browser_tab_list", {})
            if isinstance(result, dict) and result.get("success"):
                content = result.get("content", "")
                # Extract URLs from content (same pattern as ActionVerifier)
                urls = re.findall(r'https?://[^\s\'"\]>]+', content)
                if urls:
                    return urls[0]
        except:
            pass
        return "unknown"
    
    def _truncate_snapshot(self, snapshot: Any, max_chars: int = 15000) -> str:
        """Truncate snapshot to prevent context overflow."""
        text = str(snapshot) if not isinstance(snapshot, str) else snapshot
        if len(text) > max_chars:
            half = max_chars // 2
            return text[:half] + "\n\n[...truncated...]\n\n" + text[-half:]
        return text
```

### 2. Browser Orchestrator (`orchestrator.py`)

```python
"""
Browser Orchestrator - Manages sequences of Ralph Loops.

Holds the task plan and progress. Individual loops are stateless.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Optional, List, Callable
from enum import Enum

from app.mcp.playwright_client import PlaywrightClient
from .ralph_loop import RalphLoop, LoopConfig, RalphResult, LoopExitReason

logger = logging.getLogger(__name__)


class FailureMode(Enum):
    """How to handle loop failures."""
    FAIL_FAST = "fail_fast"      # Stop everything on first required failure
    SKIP_CYCLE = "skip_cycle"    # Skip rest of current cycle, continue to next
    CONTINUE = "continue"        # Log failure and continue (dangerous)


@dataclass
class LoopTask:
    """A single Ralph loop to execute."""
    name: str
    task: str
    success_criteria: str
    max_iterations: int = 15
    timeout_seconds: int = 120
    required: bool = True  # If False, failure doesn't trigger failure mode


@dataclass
class OrchestrationPlan:
    """Plan for executing multiple Ralph loops."""
    goal: str
    loops: List[LoopTask]
    repeat_count: int = 1  # For "apply to 10 jobs" style tasks
    skill_name: Optional[str] = None
    failure_mode: FailureMode = FailureMode.FAIL_FAST
    min_success_rate: float = 0.0  # 0 = any failure is overall failure


@dataclass
class OrchestrationResult:
    """Result of orchestrated execution."""
    success: bool
    completed_cycles: int
    total_cycles: int
    completed_loops: int
    total_loops: int
    iterations_used: int
    elapsed_seconds: float
    summary: str
    details: List[dict] = field(default_factory=list)
    failure_reason: Optional[str] = None


class BrowserOrchestrator:
    """
    Orchestrates multiple Ralph Loops for complex tasks.
    
    Example: "Apply to 10 jobs" becomes:
    - Loop 1: Find next Easy Apply job (repeat 10x)
    - Loop 2: Complete application (repeat 10x)  
    - Loop 3: Return to list (repeat 10x)
    
    Failure modes:
    - FAIL_FAST: Stop everything on first required-loop failure
    - SKIP_CYCLE: Skip rest of current cycle, try next cycle
    - CONTINUE: Log and continue (use with caution)
    """
    
    def __init__(
        self,
        playwright: PlaywrightClient,
        model: str = "x-ai/grok-4.1-mini"
    ):
        self.playwright = playwright
        self.model = model
        self.skill_content: Optional[str] = None
    
    async def load_skill(self, skill_name: str) -> bool:
        """Load a skill for use in loops."""
        from .skills.registry import get_skill_registry
        registry = get_skill_registry()
        content = registry.load_skill(skill_name)
        if content:
            self.skill_content = content
            return True
        return False
    
    async def execute_plan(
        self,
        plan: OrchestrationPlan,
        on_progress: Optional[Callable[[int, int, str], None]] = None
    ) -> OrchestrationResult:
        """
        Execute an orchestration plan.
        
        Args:
            plan: The plan to execute
            on_progress: Callback(completed_cycles, total_cycles, status_message)
        """
        from time import time
        start_time = time()
        
        if plan.skill_name:
            await self.load_skill(plan.skill_name)
        
        total_loops = len(plan.loops) * plan.repeat_count
        completed_loops = 0
        completed_cycles = 0
        iterations_used = 0
        details = []
        failure_reason = None
        
        for cycle in range(plan.repeat_count):
            if on_progress:
                on_progress(
                    completed_cycles, plan.repeat_count,
                    f"Starting cycle {cycle + 1}/{plan.repeat_count}"
                )
            
            cycle_success = True
            
            for loop_task in plan.loops:
                if on_progress:
                    on_progress(
                        completed_cycles, plan.repeat_count,
                        f"Cycle {cycle + 1}: {loop_task.name}"
                    )
                
                config = LoopConfig(
                    task=loop_task.task,
                    success_criteria=loop_task.success_criteria,
                    max_iterations=loop_task.max_iterations,
                    timeout_seconds=loop_task.timeout_seconds,
                    model=self.model,
                    skill_context=self.skill_content
                )
                
                ralph = RalphLoop(config, self.playwright)
                result = await ralph.run()
                
                iterations_used += result.iterations
                details.append({
                    "cycle": cycle + 1,
                    "loop": loop_task.name,
                    "success": result.success,
                    "exit_reason": result.exit_reason.value,
                    "iterations": result.iterations,
                    "elapsed_seconds": result.elapsed_seconds,
                    "message": result.final_message
                })
                
                if result.success:
                    completed_loops += 1
                elif loop_task.required:
                    # Required loop failed
                    cycle_success = False
                    failure_reason = f"Required loop '{loop_task.name}' failed: {result.final_message}"
                    
                    if plan.failure_mode == FailureMode.FAIL_FAST:
                        logger.error(f"[ORCHESTRATOR] {failure_reason} - aborting (FAIL_FAST)")
                        return OrchestrationResult(
                            success=False,
                            completed_cycles=completed_cycles,
                            total_cycles=plan.repeat_count,
                            completed_loops=completed_loops,
                            total_loops=total_loops,
                            iterations_used=iterations_used,
                            elapsed_seconds=time() - start_time,
                            summary=f"Aborted: {failure_reason}",
                            details=details,
                            failure_reason=failure_reason
                        )
                    elif plan.failure_mode == FailureMode.SKIP_CYCLE:
                        logger.warning(f"[ORCHESTRATOR] {failure_reason} - skipping rest of cycle")
                        break  # Break inner loop, continue to next cycle
                    # CONTINUE mode: just log and continue
                    else:
                        logger.warning(f"[ORCHESTRATOR] {failure_reason} - continuing anyway")
                else:
                    # Optional loop failed - continue
                    completed_loops += 1  # Count as "attempted"
            
            if cycle_success:
                completed_cycles += 1
            
            # Brief pause between cycles
            if cycle < plan.repeat_count - 1:
                await asyncio.sleep(1)
        
        # Determine overall success
        if plan.min_success_rate > 0:
            success_rate = completed_cycles / plan.repeat_count
            success = success_rate >= plan.min_success_rate
        else:
            # Default: all cycles must succeed
            success = completed_cycles == plan.repeat_count
        
        return OrchestrationResult(
            success=success,
            completed_cycles=completed_cycles,
            total_cycles=plan.repeat_count,
            completed_loops=completed_loops,
            total_loops=total_loops,
            iterations_used=iterations_used,
            elapsed_seconds=time() - start_time,
            summary=self._generate_summary(completed_cycles, plan.repeat_count, details),
            details=details,
            failure_reason=failure_reason if not success else None
        )
    
    def _generate_summary(
        self, 
        completed_cycles: int, 
        total_cycles: int,
        details: List[dict]
    ) -> str:
        """Generate human-readable summary."""
        successful_loops = sum(1 for d in details if d["success"])
        failed_loops = len(details) - successful_loops
        
        return (
            f"Completed {completed_cycles}/{total_cycles} cycles. "
            f"Loops: {successful_loops} succeeded, {failed_loops} failed."
        )


# Pre-built plans for common tasks

def linkedin_apply_plan(job_query: str, count: int = 10) -> OrchestrationPlan:
    """Pre-built plan for LinkedIn job applications."""
    return OrchestrationPlan(
        goal=f"Apply to {count} '{job_query}' jobs on LinkedIn",
        skill_name="linkedin_jobs",
        repeat_count=count,
        failure_mode=FailureMode.SKIP_CYCLE,  # Skip failed jobs, try next
        min_success_rate=0.5,  # 50% success is acceptable
        loops=[
            LoopTask(
                name="find_job",
                task=f"Find and click the next Easy Apply job for '{job_query}'",
                success_criteria="Job detail page visible with 'Easy Apply' button",
                max_iterations=5,
                timeout_seconds=60
            ),
            LoopTask(
                name="apply",
                task="Complete the Easy Apply application form",
                success_criteria="'Application submitted' or 'Applied' confirmation visible",
                max_iterations=20,
                timeout_seconds=180
            ),
            LoopTask(
                name="return_to_list",
                task="Close any modals and return to the job search results",
                success_criteria="Job search results list visible",
                max_iterations=3,
                timeout_seconds=30,
                required=False  # Not critical if this fails
            )
        ]
    )


def pagespeed_audit_plan(urls: List[str]) -> OrchestrationPlan:
    """Pre-built plan for PageSpeed Insights audits."""
    return OrchestrationPlan(
        goal=f"Run PageSpeed audits on {len(urls)} URLs",
        skill_name="pagespeed_insights",
        repeat_count=len(urls),
        failure_mode=FailureMode.SKIP_CYCLE,
        min_success_rate=0.8,  # 80% success required
        loops=[
            LoopTask(
                name="navigate_psi",
                task="Navigate to PageSpeed Insights (pagespeed.web.dev)",
                success_criteria="PageSpeed Insights page with URL input visible",
                max_iterations=3,
                timeout_seconds=30
            ),
            LoopTask(
                name="run_audit",
                task="Enter URL and run analysis",
                success_criteria="Analysis results showing performance score",
                max_iterations=10,
                timeout_seconds=120
            ),
            LoopTask(
                name="extract_results",
                task="Extract performance scores and key metrics",
                success_criteria="Scores extracted (look for numbers 0-100)",
                max_iterations=3,
                timeout_seconds=30
            )
        ]
    )
```

### 3. Specialized Tool Routing

When a Ralph loop needs specialized capabilities (cover letter writing, visual click), it should call them as **tools**, not sub-agents:

```python
# tools.py - Add specialized tool routing

from app.services.llm_service import get_llm_client

SPECIALIZED_TOOLS = {
    "write_cover_letter": {
        "model": "anthropic/claude-sonnet-4",
        "description": "Write a cover letter for a job application",
    },
    "visual_click": {
        "model": "anthropic/claude-sonnet-4",
        "description": "Click an element using visual analysis when accessibility fails",
    },
    "extract_structured_data": {
        "model": "x-ai/grok-4.1-fast",
        "description": "Extract structured data from page content",
    }
}


async def handle_cover_letter(
    job_title: str,
    company: str,
    job_requirements: str,
    user_resume: str
) -> str:
    """Generate a cover letter using Sonnet for quality."""
    llm = get_llm_client()
    
    prompt = f"""Write a professional cover letter for:

Job Title: {job_title}
Company: {company}

Job Requirements:
{job_requirements}

Candidate Background:
{user_resume[:3000]}

Guidelines:
- 3 paragraphs max
- Specific to this job, not generic
- Reference 2-3 key requirements
- Professional but personable tone
- Under 300 words
"""
    
    response = await llm.chat.completions.create(
        model="anthropic/claude-sonnet-4",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=1000
    )
    
    return response.choices[0].message.content


async def handle_visual_click(
    target_description: str,
    screenshot_base64: str
) -> dict:
    """Use Claude vision to find and click an element."""
    llm = get_llm_client()
    
    # Claude vision API call
    response = await llm.chat.completions.create(
        model="anthropic/claude-sonnet-4",
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": screenshot_base64
                        }
                    },
                    {
                        "type": "text",
                        "text": f"""Find the element: {target_description}

Return the center coordinates as JSON: {{"x": <number>, "y": <number>}}

If you cannot find the element, return: {{"error": "Element not found"}}"""
                    }
                ]
            }
        ],
        max_tokens=100
    )
    
    import json
    return json.loads(response.choices[0].message.content)
```

---

## Integration with Existing Architecture

### Update `agent.py`

The existing Browser Agent can use Ralph loops internally:

```python
# agent.py - Updated to use Ralph loops for execution

from .ralph_loop import RalphLoop, LoopConfig
from .orchestrator import BrowserOrchestrator, linkedin_apply_plan, FailureMode

class BrowserAgent:
    """Browser Agent now uses Ralph Loops for reliable execution."""
    
    async def run(self, task: str, context: dict = None) -> dict:
        # Existing: Load skill
        skill_content = self._load_skill_for_task(task)
        
        # NEW: Decompose task into Ralph loops
        plan = await self._create_execution_plan(task, context)
        
        # NEW: Execute via orchestrator
        orchestrator = BrowserOrchestrator(
            self.playwright,
            model="x-ai/grok-4.1-mini"
        )
        orchestrator.skill_content = skill_content
        
        result = await orchestrator.execute_plan(
            plan,
            on_progress=self._report_progress
        )
        
        return {
            "success": result.success,
            "result": result.summary,
            "completed": result.completed_cycles,
            "total": result.total_cycles,
            "details": result.details,
            "failure_reason": result.failure_reason
        }
    
    async def _create_execution_plan(
        self,
        task: str,
        context: dict
    ) -> OrchestrationPlan:
        """Use LLM to decompose task into Ralph loops."""
        # For known patterns, use pre-built plans
        if "linkedin" in task.lower() and "apply" in task.lower():
            count = context.get("target_count", 10) if context else 10
            return linkedin_apply_plan(task, count)
        
        # For unknown tasks, have LLM create the plan
        return await self._llm_create_plan(task)
```

---

## Model Selection Strategy

| Component | Model | Why |
|-----------|-------|-----|
| Ralph Loop iterations | `grok-4.1-mini` | Fast, cheap, many calls |
| Success verification | `grok-4.1-mini` | Simple yes/no check |
| Cover letter writing | `claude-sonnet-4` | Quality matters |
| Visual click fallback | `claude-sonnet-4` | Vision capability |
| Task decomposition | `grok-4.1-fast` | Complex reasoning |
| Margot orchestration | `grok-4.1-fast` | Full context, decisions |

**Cost projection:**
- 15 iterations × $0.001 = $0.015 per loop
- 3 loops per job application = $0.045
- 10 job applications = $0.45
- Plus cover letters (Sonnet): ~$0.10 each = $1.00 for 10
- **Total for 10 applications: ~$1.50**

---

## Acceptance Criteria

### Functional Requirements
- [ ] Ralph Loop executes until success criteria verified (not just LLM claim)
- [ ] Fresh context each iteration (no history accumulation)
- [ ] Browser state correctly detected as "memory"
- [ ] Nested loops work for multi-job applications
- [ ] Specialized tools (cover letter, visual click) callable from loops
- [ ] Graceful failure when max iterations or timeout reached
- [ ] **Uses existing ActionVerifier for action verification**
- [ ] **Uses existing LoopDetector to prevent infinite loops**
- [ ] **Uses existing fallbacks.py for alternative approaches**
- [ ] **Element targeting uses ref IDs from snapshots (not text)**
- [ ] **Timeout enforced with asyncio.wait_for**
- [ ] **LLM "complete" claims are re-verified before accepting**
- [ ] **Orchestrator failure_mode is explicit and configurable**

### Performance Requirements
- [ ] Per-iteration latency < 3 seconds
- [ ] 10 job applications complete in < 30 minutes
- [ ] Context size stays constant regardless of task length
- [ ] No model performance degradation over long tasks

### Integration Requirements
- [ ] Works with existing skill framework
- [ ] Margot can monitor and intervene
- [ ] Progress reported to frontend
- [ ] Existing browser_control tool interface unchanged
- [ ] **Uses app's LLM service wrapper (not direct AsyncOpenAI)**
- [ ] **Tool names match actual Playwright MCP tools (browser_tab_list, etc.)**

### API Alignment Requirements (CRITICAL)
- [ ] **LoopDetector API**: Uses `record_action(action_dict, url, step_index)` then `check_for_loop()` - NOT `detect_loop()`
- [ ] **ActionVerifier return shape**: Uses `verified["verified"]` and `verified.get("assumed")` - NOT `.success`
- [ ] **browser_snapshot response**: Extracts `result.get("content", "")` from `{"success": bool, "content": str}`
- [ ] **browser_tab_list response**: Extracts URLs via regex from `result.get("content", "")` - NOT list access
- [ ] **LoopDetector step_index**: Passes `self.iteration` as step index to `record_action()`

---

## Testing Plan

### Test 1: Single Ralph Loop
```python
async def test_single_loop():
    config = LoopConfig(
        task="Click the 'Sign In' button",
        success_criteria="Login form visible with email field",
        max_iterations=5,
        timeout_seconds=60
    )
    ralph = RalphLoop(config, playwright)
    result = await ralph.run()
    
    assert result.success
    assert result.iterations <= 5
    assert result.elapsed_seconds < 60
```

### Test 2: Timeout Enforcement
```python
async def test_timeout():
    config = LoopConfig(
        task="Do something slow",
        success_criteria="Never happens",
        max_iterations=100,
        timeout_seconds=5  # Short timeout
    )
    result = await RalphLoop(config, playwright).run()
    
    assert not result.success
    assert result.exit_reason == LoopExitReason.TIMEOUT
    assert result.elapsed_seconds < 6  # Some buffer
```

### Test 3: Verification of LLM Claims
```python
async def test_llm_complete_verified():
    # Mock LLM to claim complete when it's not
    # Verify the loop continues when verification fails
    pass
```

### Test 4: Ref-Based Element Targeting
```python
async def test_ref_targeting():
    # Verify prompts instruct LLM to use ref IDs
    # Verify actions use ref= format
    pass
```

### Test 5: Integration with Existing Verifier
```python
async def test_uses_action_verifier():
    config = LoopConfig(...)
    ralph = RalphLoop(config, playwright)
    
    # Verify ActionVerifier is instantiated and used
    assert ralph.verifier is not None
    
    # Execute and verify capture_state/verify_action are called
    pass
```

### Test 6: Orchestrator Failure Modes
```python
async def test_fail_fast():
    plan = OrchestrationPlan(
        goal="Test",
        loops=[LoopTask(name="will_fail", task="...", success_criteria="impossible", required=True)],
        repeat_count=3,
        failure_mode=FailureMode.FAIL_FAST
    )
    result = await orchestrator.execute_plan(plan)
    
    assert not result.success
    assert result.completed_cycles == 0
    assert "Aborted" in result.summary
```

### Test 7: API Alignment - LoopDetector
```python
async def test_loop_detector_api():
    """Verify we use the correct LoopDetector API."""
    config = LoopConfig(...)
    ralph = RalphLoop(config, playwright)
    
    # Mock LoopDetector
    mock_detector = MagicMock()
    ralph.loop_detector = mock_detector
    
    # Execute an action
    await ralph._execute_with_verification("browser_click", {"element": "ref=e5"})
    
    # Verify record_action was called (NOT detect_loop)
    mock_detector.record_action.assert_called_once()
    call_args = mock_detector.record_action.call_args
    
    # Verify arguments: (action_dict, url, step_index)
    action_dict = call_args[0][0]
    assert action_dict["tool"] == "browser_click"
    assert "params" in action_dict
    
    # Verify check_for_loop is called after record_action
    mock_detector.check_for_loop.assert_called()
```

### Test 8: API Alignment - ActionVerifier Response
```python
async def test_action_verifier_response_shape():
    """Verify we correctly handle ActionVerifier dict response."""
    config = LoopConfig(...)
    ralph = RalphLoop(config, playwright)
    
    # Mock verifier to return dict (not object with .success)
    ralph.verifier.verify_action = AsyncMock(return_value={
        "verified": False,
        "assumed": False,
        "details": "Click had no effect",
        "recommendation": "Try pressing Enter"
    })
    
    # This should NOT raise AttributeError for .success
    await ralph._execute_with_verification("browser_click", {"element": "ref=e5"})
```

### Test 9: API Alignment - Tool Response Shapes
```python
async def test_tool_response_parsing():
    """Verify we correctly parse tool response dicts."""
    config = LoopConfig(...)
    ralph = RalphLoop(config, playwright)
    
    # Mock browser_snapshot response
    ralph.playwright.call_tool = AsyncMock(side_effect=lambda tool, params: {
        "browser_snapshot": {"success": True, "content": "<html>...</html>"},
        "browser_tab_list": {"success": True, "content": "Tab 1: https://example.com\nTab 2: https://other.com"}
    }.get(tool, {}))
    
    state = await ralph._get_fresh_state()
    
    # Should extract content, not use raw dict
    assert "success" not in str(state["content"])
    assert "<html>" in state["content"] or state["content"] == ""
    
    # URL should be extracted via regex
    assert state["url"] == "https://example.com"
```

---

## Implementation Checklist

### Phase 1: Core Ralph Loop
- [ ] Create `ralph_loop.py` with `RalphLoop` class
- [ ] Integrate existing `ActionVerifier` from verification.py
  - [ ] Use dict access: `verified["verified"]`, `verified.get("assumed")`
  - [ ] NOT attribute access: ~~`verified.success`~~
- [ ] Integrate existing `LoopDetector` from loop_detector.py
  - [ ] Use `record_action(action_dict, url, step_index)` then `check_for_loop()`
  - [ ] NOT: ~~`detect_loop(action, params)`~~
  - [ ] Pass `self.iteration` as step_index
- [ ] Integrate existing fallbacks from fallbacks.py
- [ ] Handle tool response shapes correctly:
  - [ ] `browser_snapshot`: `result.get("content", "")` from `{success, content}` dict
  - [ ] `browser_tab_list`: Extract URLs via regex from content string
- [ ] Implement timeout with `asyncio.wait_for`
- [ ] Implement ref-based element targeting in prompts
- [ ] Implement re-verification of LLM "complete" claims
- [ ] Use app's LLM service wrapper (not direct AsyncOpenAI)
- [ ] Add JSON parsing fallback for models without response_format

### Phase 2: Orchestrator
- [ ] Create `orchestrator.py` with `BrowserOrchestrator`
- [ ] Implement explicit failure modes (FAIL_FAST, SKIP_CYCLE, CONTINUE)
- [ ] Implement min_success_rate threshold
- [ ] Add pre-built plans (LinkedIn, PageSpeed)
- [ ] Add progress callbacks
- [ ] Fix tool names (browser_tab_list, etc.)

### Phase 3: Specialized Tools
- [ ] Add `write_cover_letter` tool (uses app LLM wrapper)
- [ ] Add `visual_click` fallback tool
- [ ] Add `extract_structured_data` tool

### Phase 4: Integration
- [ ] Update `agent.py` to use orchestrator
- [ ] Add Margot escalation hooks
- [ ] Update frontend progress display
- [ ] Test end-to-end flows

### Phase 5: Testing & Optimization
- [ ] Unit tests for Ralph Loop
- [ ] Integration tests for orchestrator
- [ ] Verify existing reliability layers are used
- [ ] Performance benchmarks
- [ ] Cost analysis verification

---

## References

- [Ralph Wiggum - Vercel Labs](https://github.com/vercel-labs/ralph-loop-agent)
- [Geoffrey Huntley - Original Pattern](https://paddo.dev/blog/ralph-wiggum-autonomous-loops/)
- [11 Tips for AI Coding with Ralph Wiggum](https://www.aihero.dev/tips-for-ai-coding-with-ralph-wiggum)
- BROWSER-003: Browser Agent Loop (existing)
- BROWSER-005: Skills Framework (existing)
- BROWSER-007: Reliability & Verification (existing) - **MUST INTEGRATE**
- BROWSER-008: Reliability Layer Fixes (existing) - **MUST INTEGRATE**

---

## Files to Create/Modify

**New files:**
- `app/services/browser_control/ralph_loop.py` - Core loop implementation
- `app/services/browser_control/orchestrator.py` - Multi-loop orchestration

**Modified files:**
- `app/services/browser_control/agent.py` - Use orchestrator internally
- `app/services/browser_control/tools.py` - Add specialized tool routing
- `computer-use/STATUS.md` - Add this ticket

**Existing files to reuse (NOT replace):**
- `app/services/browser_control/verification.py` - ActionVerifier
- `app/services/browser_control/loop_detector.py` - LoopDetector
- `app/services/browser_control/fallbacks.py` - Fallback strategies
