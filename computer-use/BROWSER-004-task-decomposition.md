# BROWSER-004: Task Decomposition & Completion Tracking

**Status:** ✅ Complete (Needs Testing)  
**Priority:** P0 - Critical  
**Effort:** 2-3 hours  
**Dependencies:** BROWSER-003 ✅

---

## Problem

Browser Agent starts tasks but doesn't complete them. Even with the observe-act loop, it:
1. Does 1-2 steps then declares "success"
2. Loses track of the original goal
3. Has no mechanism to verify task completion

**Example failure:**
```
Task: "Navigate to linkedin, click jobs, search 'junior ai developer'"

What happens:
  Step 1: Navigate to linkedin.com ✓
  Step 2: "I've navigated to LinkedIn!" ← STOPS HERE

What should happen:
  Step 1: Navigate to linkedin.com ✓
  Step 2: Click Jobs ✓
  Step 3: Type in search box ✓
  Step 4: Press Enter ✓
  Step 5: Verify results shown ✓
  Step 6: "Found junior AI developer jobs on LinkedIn" ← DONE
```

---

## Solution: Task Decomposition

Before executing, break the task into a checklist. Track completion. Don't stop until ALL steps are done.

```
┌─────────────────────────────────────────────────────────────┐
│                      BROWSER AGENT                           │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  PHASE 1: DECOMPOSE                                  │   │
│  │                                                      │   │
│  │  Task: "Go to linkedin, click jobs, search 'AI'"     │   │
│  │                                                      │   │
│  │  Steps:                                              │   │
│  │  □ 1. Navigate to linkedin.com                       │   │
│  │  □ 2. Find and click "Jobs" link/button             │   │
│  │  □ 3. Locate the job search input field             │   │
│  │  □ 4. Type "junior ai developer"                    │   │
│  │  □ 5. Submit search (Enter or click button)         │   │
│  │  □ 6. Verify job results are displayed              │   │
│  └──────────────────────────────────────────────────────┘   │
│                           │                                  │
│                           ▼                                  │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  PHASE 2: EXECUTE WITH TRACKING                      │   │
│  │                                                      │   │
│  │  Steps:                                              │   │
│  │  ✓ 1. Navigate to linkedin.com                       │   │
│  │  ✓ 2. Find and click "Jobs" link/button             │   │
│  │  → 3. Locate the job search input field  ← CURRENT  │   │
│  │  □ 4. Type "junior ai developer"                    │   │
│  │  □ 5. Submit search                                 │   │
│  │  □ 6. Verify job results are displayed              │   │
│  │                                                      │   │
│  │  Progress: 2/6 complete                              │   │
│  └──────────────────────────────────────────────────────┘   │
│                           │                                  │
│                           ▼                                  │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  PHASE 3: COMPLETION CHECK                           │   │
│  │                                                      │   │
│  │  All steps complete? NO → Continue executing         │   │
│  │  All steps complete? YES → Return success            │   │
│  │  Step failed 3 times? → Return failure with reason   │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

---

## Implementation

### 1. Update Agent Loop (`agent.py`)

```python
class BrowserAgent:
    """Browser Agent with task decomposition."""

    async def run(self, task: str, on_step: Optional[Callable] = None) -> dict:
        """Execute a browser task with decomposition and tracking."""
        
        # PHASE 1: Decompose task into steps
        steps = await self._decompose_task(task)
        
        if not steps:
            return {"success": False, "error": "Could not decompose task into steps"}
        
        logger.info(f"Task decomposed into {len(steps)} steps:")
        for i, step in enumerate(steps, 1):
            logger.info(f"  {i}. {step['description']}")
        
        # Track completion
        completed_steps = []
        current_step_index = 0
        retry_count = 0
        max_retries_per_step = 3
        
        # PHASE 2: Execute with tracking
        for iteration in range(self.max_steps):
            # Check if all steps complete
            if current_step_index >= len(steps):
                return {
                    "success": True,
                    "result": f"Completed all {len(steps)} steps: {task}",
                    "steps_completed": completed_steps,
                    "iterations": iteration
                }
            
            current_step = steps[current_step_index]
            
            # Observe current page
            snapshot = await self._get_snapshot()
            current_url = await self._get_current_url()
            
            # Report progress
            if on_step:
                await on_step({
                    "iteration": iteration + 1,
                    "current_step": current_step_index + 1,
                    "total_steps": len(steps),
                    "step_description": current_step["description"],
                    "completed": completed_steps,
                    "url": current_url
                })
            
            # Decide action for current step
            action = await self._get_action_for_step(
                task=task,
                current_step=current_step,
                step_index=current_step_index,
                total_steps=len(steps),
                completed_steps=completed_steps,
                page_content=snapshot,
                current_url=current_url
            )
            
            # Check if step is complete
            if action.get("step_complete"):
                completed_steps.append({
                    "index": current_step_index,
                    "description": current_step["description"],
                    "iterations": retry_count + 1
                })
                current_step_index += 1
                retry_count = 0
                continue
            
            # Check for failure
            if action.get("step_failed"):
                retry_count += 1
                if retry_count >= max_retries_per_step:
                    return {
                        "success": False,
                        "error": f"Failed step {current_step_index + 1}: {current_step['description']}",
                        "reason": action.get("reason", "Unknown"),
                        "steps_completed": completed_steps
                    }
                continue
            
            # Execute action
            tool_name = action.get("tool")
            tool_params = action.get("params", {})
            
            if tool_name:
                try:
                    await self.playwright.call_tool(tool_name, tool_params)
                except Exception as e:
                    logger.error(f"Action failed: {e}")
                    retry_count += 1
            
            # Brief pause
            await asyncio.sleep(0.5)
        
        return {
            "success": False,
            "error": "Max iterations reached",
            "steps_completed": completed_steps,
            "steps_remaining": len(steps) - current_step_index
        }

    async def _decompose_task(self, task: str) -> list[dict]:
        """Break task into discrete steps."""
        
        messages = [
            {"role": "system", "content": TASK_DECOMPOSITION_PROMPT},
            {"role": "user", "content": f"Task: {task}"}
        ]
        
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.1,
            max_tokens=1000,
            response_format={"type": "json_object"}
        )
        
        result = json.loads(response.choices[0].message.content)
        return result.get("steps", [])

    async def _get_action_for_step(
        self,
        task: str,
        current_step: dict,
        step_index: int,
        total_steps: int,
        completed_steps: list,
        page_content: str,
        current_url: str
    ) -> dict:
        """Decide action to accomplish current step."""
        
        completed_text = "\n".join(
            f"  ✓ {s['index']+1}. {s['description']}" 
            for s in completed_steps
        ) if completed_steps else "  (none yet)"
        
        messages = [
            {"role": "system", "content": STEP_EXECUTION_PROMPT},
            {"role": "user", "content": f"""
OVERALL TASK: {task}

PROGRESS: Step {step_index + 1} of {total_steps}

COMPLETED STEPS:
{completed_text}

CURRENT STEP: {current_step['description']}

CURRENT URL: {current_url}

PAGE CONTENT:
{page_content[:10000]}

What action should I take to complete the current step?
"""}
        ]
        
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.1,
            max_tokens=500,
            response_format={"type": "json_object"}
        )
        
        return json.loads(response.choices[0].message.content)
```

### 2. New Prompts (`prompts.py`)

```python
TASK_DECOMPOSITION_PROMPT = """You are a task planner for browser automation.

Given a task, break it down into discrete, sequential steps that can be verified.

Rules:
1. Each step should be ONE action (navigate, click, type, etc.)
2. Include verification steps where needed (e.g., "Verify results are shown")
3. Be specific about what to look for (e.g., "Click the 'Jobs' link in the navigation")
4. Order matters - steps must be sequential
5. Usually 3-10 steps for typical tasks

Respond with JSON:
{
  "steps": [
    {"description": "Navigate to linkedin.com", "type": "navigate"},
    {"description": "Find and click 'Jobs' in the navigation menu", "type": "click"},
    {"description": "Locate the job search input field", "type": "find"},
    {"description": "Type 'junior ai developer' in the search field", "type": "type"},
    {"description": "Press Enter or click search button to submit", "type": "submit"},
    {"description": "Verify job search results are displayed", "type": "verify"}
  ]
}

Step types: navigate, click, type, submit, verify, scroll, wait, select
"""


STEP_EXECUTION_PROMPT = """You are executing ONE step of a browser automation task.

Your job is to either:
1. Take an action to accomplish the current step
2. Confirm the step is already complete
3. Report the step cannot be completed

Response format (JSON):

## To take an action:
{
  "reasoning": "The Jobs link is visible in the nav, clicking it",
  "tool": "browser_click",
  "params": {"element": "Jobs"}
}

## If step is already complete (page state shows it's done):
{
  "step_complete": true,
  "reasoning": "The job search results are already visible on the page"
}

## If step cannot be completed:
{
  "step_failed": true,
  "reason": "Cannot find the Jobs link - may need to log in first"
}

Available tools:
- browser_navigate: {"url": "https://..."}
- browser_click: {"element": "text or description"}
- browser_type: {"element": "field description", "text": "what to type"}
- browser_press_key: {"key": "Enter"}
- browser_select_option: {"element": "dropdown", "value": "option"}
- browser_scroll: {"direction": "down"} 
- browser_wait_for: {"text": "text to wait for"}

Focus ONLY on the current step. Don't try to do multiple steps at once.
"""
```

---

## Example Execution

```
Task: "Go to linkedin, click jobs, search 'junior ai developer'"

PHASE 1 - DECOMPOSITION:
┌────────────────────────────────────────────────────────────┐
│ Steps:                                                      │
│ □ 1. Navigate to linkedin.com                              │
│ □ 2. Find and click 'Jobs' in the navigation menu          │
│ □ 3. Locate the job search input field                     │
│ □ 4. Type 'junior ai developer' in the search field        │
│ □ 5. Press Enter or click search button                    │
│ □ 6. Verify job search results are displayed               │
└────────────────────────────────────────────────────────────┘

PHASE 2 - EXECUTION:

Iteration 1:
  Current step: 1. Navigate to linkedin.com
  Action: browser_navigate(url="https://linkedin.com")
  Result: Page loaded
  → Step 1 complete ✓

Iteration 2:
  Current step: 2. Find and click 'Jobs'
  Page shows: Navigation with Home, Network, Jobs, Messaging...
  Action: browser_click(element="Jobs")
  Result: Clicked
  → Step 2 complete ✓

Iteration 3:
  Current step: 3. Locate job search input
  Page shows: Jobs page with search bar
  Response: {"step_complete": true, "reasoning": "Search input is visible"}
  → Step 3 complete ✓

Iteration 4:
  Current step: 4. Type 'junior ai developer'
  Action: browser_type(element="Search jobs", text="junior ai developer")
  Result: Typed
  → Step 4 complete ✓

Iteration 5:
  Current step: 5. Submit search
  Action: browser_press_key(key="Enter")
  Result: Pressed
  → Step 5 complete ✓

Iteration 6:
  Current step: 6. Verify results
  Page shows: "1,234 results for junior ai developer"
  Response: {"step_complete": true, "reasoning": "Search results visible"}
  → Step 6 complete ✓

PHASE 3 - COMPLETION:
  All 6 steps complete!
  Return: {
    "success": true,
    "result": "Completed all 6 steps: Go to linkedin, click jobs, search 'junior ai developer'"
  }
```

---

## Key Changes from BROWSER-003

| BROWSER-003 (Current) | BROWSER-004 (This Ticket) |
|-----------------------|---------------------------|
| Vague "is task done?" check | Explicit step checklist |
| LLM decides when complete | Complete when ALL steps done |
| Single prompt for everything | Separate decomposition + execution prompts |
| Easy to lose track | Progress tracking (2/6 complete) |
| No retry logic per step | 3 retries per step before failing |

---

## Testing

### Test 1: LinkedIn Job Search
```
Input: "Go to linkedin, click jobs, search 'junior ai developer'"
Expected: 6 steps decomposed, all complete, results shown
```

### Test 2: Twitter Post
```
Input: "Go to x.com and post 'Hello from Margot'"
Expected: ~5-7 steps including login handling if needed
```

### Test 3: Google Search
```
Input: "Search Google for 'best mechanical keyboards 2025'"
Expected: 3-4 steps, quick completion
```

### Test 4: Complex Form
```
Input: "Go to pagespeed.web.dev, enter 'https://gatedepot.com', click Analyze"
Expected: 4-5 steps, waits for results
```

---

## Success Criteria

- [ ] Tasks are decomposed into 3-10 explicit steps
- [ ] Progress is tracked (step 2/6, step 3/6...)
- [ ] Agent doesn't stop until ALL steps complete
- [ ] Failed steps are retried up to 3 times
- [ ] Clear error messages when steps fail
- [ ] LinkedIn job search completes fully
- [ ] Twitter posting completes fully

---

## Files Modified

```
app/services/browser_control/
├── agent.py      # Add decomposition + tracking
└── prompts.py    # Add TASK_DECOMPOSITION_PROMPT, STEP_EXECUTION_PROMPT
```

---

## Implementation Checklist

- [ ] Add `_decompose_task()` method
- [ ] Add `_get_action_for_step()` method  
- [ ] Update `run()` with step tracking loop
- [ ] Add `TASK_DECOMPOSITION_PROMPT`
- [ ] Add `STEP_EXECUTION_PROMPT`
- [ ] Update `on_step` callback with progress info
- [ ] Test with LinkedIn job search
- [ ] Test with Twitter post
- [ ] Test with PageSpeed audit
