# BROWSER-003: Browser Agent Loop

**Status:** 🔴 Not Started  
**Priority:** P0 - Critical  
**Effort:** 1 day  
**Dependencies:** BROWSER-001 ✅, BROWSER-002 (in progress)

---

## Problem

Current browser control has two issues:

### Issue 1: Tool Refusal
Coordinator sometimes claims it doesn't have browser access, requiring users to force it.

### Issue 2: Sequential Task Failure
Multi-step tasks fail because coordinator plans everything upfront without observing results:

```
User: "Go to x.com and post 'Hello'"

What happens:
1. browser_navigate("x.com") ✓
2. browser_click("compose") ✗ — Failed! Login page appeared, no compose button
3. Coordinator confused, gives up or hallucinates
```

---

## Solution

Create a **Browser Agent** with an observe-act loop, identical pattern to Mac Agent:

```
┌─────────────────────────────────────────────────────────────┐
│                      BROWSER AGENT                           │
│                                                              │
│  ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐  │
│  │ OBSERVE │───▶│  THINK  │───▶│   ACT   │───▶│ RECORD  │  │
│  │snapshot │    │ what's  │    │ execute │    │ history │  │
│  │ page    │    │ next?   │    │ action  │    │         │  │
│  └─────────┘    └─────────┘    └─────────┘    └─────────┘  │
│       ▲                                            │        │
│       └────────────────────────────────────────────┘        │
│                     Loop until done                          │
└─────────────────────────────────────────────────────────────┘
```

**Key difference from current approach:**
- Current: Plan all steps → Execute blindly
- New: Observe → Decide ONE action → Execute → Observe again → Repeat

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────────────┐
│                         MARGOT COORDINATOR                                │
│                                                                           │
│  Tools:                                                                   │
│  • browser_control(task) ──► Browser Agent (this ticket)                  │
│  • mac_control(task) ──► Mac Agent (existing)                             │
│  • 132+ API tools                                                         │
└──────────────────────────────────────────────────────────────────────────┘
                               │
                               ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                         BROWSER AGENT                                     │
│                                                                           │
│  Input: "Go to x.com and post 'Hello'"                                   │
│                                                                           │
│  Step 1: browser_navigate("x.com")                                        │
│  Step 2: browser_snapshot() → "Login page with Sign In button"           │
│  Step 3: LLM decides: Need to log in first                                │
│  Step 4: browser_click("Sign in with Google")                             │
│  Step 5: browser_snapshot() → "Google OAuth page"                         │
│  Step 6: ... continues until task complete                                │
│                                                                           │
│  Output: {success: true, result: "Posted 'Hello' to x.com"}              │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## Implementation

### File Structure

```
margot-backend/app/services/browser_control/
├── __init__.py
├── agent.py          # BrowserAgent class with observe-act loop
├── connection.py     # Chrome CDP connection helpers (from BROWSER-002)
└── prompts.py        # System prompts for browser reasoning
```

### 1. Browser Agent (`agent.py`)

```python
"""
Browser Agent - Agentic browser control with observe-act loop.

Similar to Mac Agent, but uses Playwright tools instead of PyAutoGUI.
"""

import asyncio
import logging
from typing import Callable, Optional
from openai import AsyncOpenAI
import os

from app.mcp.playwright_client import PlaywrightClient
from .prompts import BROWSER_AGENT_SYSTEM_PROMPT
from .connection import check_chrome_connection

logger = logging.getLogger(__name__)


class BrowserAgent:
    """
    Agent that controls the browser through an observe-act loop.
    
    Each step:
    1. OBSERVE: Get page snapshot (accessibility tree)
    2. THINK: Decide what action to take next
    3. ACT: Execute the action via Playwright
    4. RECORD: Add to history for context
    5. Repeat until task complete or max steps
    """

    def __init__(
        self,
        max_steps: int = 30,
        model: str = "grok-4-1106"  # Fast reasoning model
    ):
        self.max_steps = max_steps
        self.model = model
        self.playwright: Optional[PlaywrightClient] = None
        
        self.client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.getenv("OPENROUTER_API_KEY")
        )

    async def initialize(self):
        """Initialize Playwright connection."""
        if not self.playwright:
            self.playwright = PlaywrightClient()
            await self.playwright.initialize()

    async def run(
        self,
        task: str,
        on_step: Optional[Callable] = None
    ) -> dict:
        """
        Execute a browser task with step-by-step observation.
        
        Args:
            task: What the user wants to accomplish
            on_step: Optional callback for progress updates
            
        Returns:
            {success: bool, result: str, steps: int}
        """
        # Verify Chrome is connected
        connection = await check_chrome_connection()
        if not connection:
            return {
                "success": False,
                "error": "Chrome not connected",
                "message": "Please launch Chrome with: margot-chrome"
            }

        await self.initialize()
        
        history = []
        
        for step in range(self.max_steps):
            # 1. OBSERVE: Get current page state
            try:
                snapshot = await self.playwright.call_tool("browser_snapshot", {})
                current_url = await self._get_current_url()
            except Exception as e:
                logger.error(f"Failed to get snapshot: {e}")
                snapshot = {"error": str(e)}
                current_url = "unknown"

            # 2. THINK: Decide what to do next
            action = await self._get_next_action(
                task=task,
                current_url=current_url,
                page_content=self._summarize_snapshot(snapshot),
                history=history
            )

            # 3. Report progress
            if on_step:
                await on_step({
                    "step": step + 1,
                    "url": current_url,
                    "action": action,
                    "snapshot_preview": self._summarize_snapshot(snapshot)[:500]
                })

            # 4. CHECK: Is task complete?
            if action.get("done"):
                return {
                    "success": True,
                    "result": action.get("result", "Task completed"),
                    "steps": step + 1
                }

            # 5. CHECK: Did the agent give up?
            if action.get("cannot_complete"):
                return {
                    "success": False,
                    "error": action.get("reason", "Cannot complete task"),
                    "steps": step + 1
                }

            # 6. ACT: Execute the action
            tool_name = action.get("tool")
            tool_params = action.get("params", {})
            
            try:
                result = await self.playwright.call_tool(tool_name, tool_params)
                action_success = True
                action_result = result
            except Exception as e:
                logger.error(f"Action failed: {e}")
                action_success = False
                action_result = str(e)

            # 7. RECORD: Add to history
            history.append({
                "step": step + 1,
                "url": current_url,
                "action": action,
                "success": action_success,
                "result": action_result[:500] if isinstance(action_result, str) else str(action_result)[:500]
            })

            # 8. Brief pause for page to update
            await asyncio.sleep(0.5)

        return {
            "success": False,
            "error": "Max steps reached",
            "steps": self.max_steps
        }

    async def _get_next_action(
        self,
        task: str,
        current_url: str,
        page_content: str,
        history: list[dict]
    ) -> dict:
        """
        Ask the reasoning model what action to take next.
        
        Returns:
            {tool: str, params: dict} or {done: True, result: str} or {cannot_complete: True, reason: str}
        """
        # Build history context
        history_text = ""
        if history:
            history_text = "\n\nPrevious actions:\n"
            for h in history[-10:]:  # Last 10 actions
                status = "✓" if h["success"] else "✗"
                history_text += f"  {h['step']}. [{status}] {h['action'].get('tool', 'unknown')}: {h['action'].get('reasoning', '')[:100]}\n"

        # Truncate page content if too long
        if len(page_content) > 15000:
            page_content = page_content[:7500] + "\n\n[...truncated...]\n\n" + page_content[-7500:]

        messages = [
            {"role": "system", "content": BROWSER_AGENT_SYSTEM_PROMPT},
            {"role": "user", "content": f"""
TASK: {task}

CURRENT URL: {current_url}

CURRENT PAGE CONTENT:
{page_content}
{history_text}

What action should I take next? Respond with JSON only.
"""}
        ]

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.1,
                max_tokens=1000,
                response_format={"type": "json_object"}
            )
            
            import json
            return json.loads(response.choices[0].message.content)
            
        except Exception as e:
            logger.error(f"Failed to get next action: {e}")
            return {"cannot_complete": True, "reason": f"Reasoning error: {e}"}

    async def _get_current_url(self) -> str:
        """Get current page URL."""
        try:
            # browser_snapshot typically includes URL, or we can get it from tabs
            tabs = await self.playwright.call_tool("browser_tabs", {})
            if tabs and isinstance(tabs, list) and len(tabs) > 0:
                return tabs[0].get("url", "unknown")
        except:
            pass
        return "unknown"

    def _summarize_snapshot(self, snapshot: dict) -> str:
        """Convert snapshot to readable text for the LLM."""
        if isinstance(snapshot, str):
            return snapshot
        if isinstance(snapshot, dict):
            if "error" in snapshot:
                return f"[Error getting page: {snapshot['error']}]"
            # Playwright snapshot is usually already text/accessibility tree
            return str(snapshot)
        return str(snapshot)


# Convenience function for coordinator
async def browser_control(task: str, on_step: Optional[Callable] = None) -> dict:
    """Control the browser to complete a task."""
    agent = BrowserAgent()
    return await agent.run(task, on_step=on_step)
```

### 2. System Prompt (`prompts.py`)

```python
"""
System prompts for Browser Agent.
"""

BROWSER_AGENT_SYSTEM_PROMPT = """You are a browser automation agent. Your job is to accomplish tasks by controlling a web browser.

## How You Work

1. You receive a TASK from the user
2. You see the CURRENT PAGE CONTENT (accessibility tree/DOM structure)
3. You decide ONE action to take
4. The action is executed, then you see the new page state
5. Repeat until the task is complete

## Response Format

You MUST respond with valid JSON in one of these formats:

### To take an action:
```json
{
  "reasoning": "Brief explanation of why this action",
  "tool": "browser_click",
  "params": {"element": "Sign In button"}
}
```

### When task is complete:
```json
{
  "done": true,
  "result": "Successfully posted 'Hello' to the feed"
}
```

### When task cannot be completed:
```json
{
  "cannot_complete": true,
  "reason": "The page requires authentication and no credentials were provided"
}
```

## Available Tools

### Navigation
- `browser_navigate` - Go to a URL
  params: {"url": "https://example.com"}

- `browser_navigate_back` - Go back
  params: {}

- `browser_navigate_forward` - Go forward
  params: {}

### Interaction
- `browser_click` - Click an element
  params: {"element": "Submit button"} or {"element": "ref=abc123"}

- `browser_type` - Type into a field (clears existing text first)
  params: {"element": "Search input", "text": "hello world"}

- `browser_press_key` - Press a keyboard key
  params: {"key": "Enter"} or {"key": "Tab"}

- `browser_select_option` - Select from dropdown
  params: {"element": "Country dropdown", "value": "United States"}

- `browser_hover` - Hover over element
  params: {"element": "Menu item"}

### Observation
- `browser_snapshot` - Get page content (called automatically, don't call manually)

- `browser_take_screenshot` - Take visual screenshot
  params: {}

### Waiting
- `browser_wait_for` - Wait for element or condition
  params: {"text": "Success"} or {"element": "Results loaded"}

### Tabs
- `browser_tabs` - List open tabs
  params: {}

- `browser_new_tab` - Open new tab
  params: {"url": "https://example.com"}

- `browser_close_tab` - Close current tab
  params: {}

## Finding Elements

You can reference elements by:
1. **Text content**: {"element": "Sign In"} - clicks element containing "Sign In"
2. **Role + name**: {"element": "button Submit"} - clicks button named Submit
3. **Ref ID**: {"element": "ref=abc123"} - uses the ref from snapshot

Look at the page content to find the right element. The snapshot shows:
- Element roles (button, link, textbox, etc.)
- Element names and text
- Ref IDs for precise targeting

## Important Rules

1. **ONE action per response** - Don't try to do multiple things
2. **Observe before acting** - Base your action on what you SEE, not what you expect
3. **Handle unexpected states** - Login pages, modals, errors - adapt to what appears
4. **Be specific with elements** - Use exact text or ref IDs to avoid clicking wrong things
5. **Wait when needed** - After navigation or clicks, pages may need time to load

## Common Patterns

### Logging into a site
1. Look for login/sign in button or link
2. Click it
3. Wait for login form
4. Type email/username
5. Type password (if available) or click "Continue"
6. Handle 2FA if it appears

### Posting content
1. Find compose/new post button
2. Click it
3. Wait for editor to appear
4. Type the content
5. Find and click post/submit button
6. Verify it was posted

### Searching
1. Find search input
2. Click to focus (or just type)
3. Type search query
4. Press Enter or click search button
5. Wait for results

## Error Recovery

If an action fails:
- The history will show ✗ for that step
- Try an alternative approach
- If stuck, explain why in cannot_complete

## Your Goal

Complete the user's task efficiently and reliably. Adapt to whatever the page shows you. If something unexpected happens (login wall, error message, different UI), handle it gracefully.
"""
```

### 3. Coordinator Tool Definition

```python
# app/mcp/tools/browser_control.py

"""
Browser control tool for the coordinator.
"""

from typing import Any
from app.services.browser_control.agent import browser_control

BROWSER_CONTROL_TOOL = {
    "name": "browser_control",
    "description": """Control the web browser to complete a task.

Use this for ANY browser-based task:
- Navigating to websites
- Filling out forms
- Clicking buttons and links
- Posting to social media
- Searching and extracting information
- Multi-step web workflows

The browser agent will observe the page, decide actions, and adapt to what it sees.

Examples:
- "Go to linkedin.com and search for 'AI Engineer' jobs"
- "Post 'Hello world' on twitter.com"
- "Go to google.com, search for 'Anthropic', click first result"
- "Navigate to amazon.com, search for 'mechanical keyboard', add first result to cart"

IMPORTANT: This controls a real browser. The user will see the actions happening.
""",
    "parameters": {
        "type": "object",
        "properties": {
            "task": {
                "type": "string",
                "description": "What to accomplish in the browser. Be specific about the goal."
            }
        },
        "required": ["task"]
    }
}


async def execute_browser_control(task: str, on_step=None) -> dict:
    """Execute browser control task."""
    return await browser_control(task, on_step=on_step)
```

### 4. Update Tool Router

```python
# In app/mcp/tool_router.py

from app.mcp.tools.browser_control import execute_browser_control, BROWSER_CONTROL_TOOL

# Add to tool definitions
TOOL_DEFINITIONS.append(BROWSER_CONTROL_TOOL)

# Add to routing
async def route_tool(tool_name: str, params: dict) -> dict:
    if tool_name == "browser_control":
        return await execute_browser_control(params["task"])
    
    # ... existing routing
```

### 5. Update Coordinator System Prompt

Add to coordinator's system prompt:

```markdown
## Browser Control

You have a `browser_control` tool that can accomplish any web browser task.

### When to use it:
- User asks to do something on a website
- User says [BROWSER CONTROL MODE]
- Tasks involving web pages, forms, social media posts, searches

### How to use it:
```
browser_control(task="Go to twitter.com and post 'Hello world'")
```

The browser agent will:
1. Navigate to the site
2. Handle login if needed
3. Find the right buttons/fields
4. Complete the task step by step
5. Return success/failure

### Examples:
- "Post on Twitter" → browser_control(task="Go to twitter.com and post 'Hello world'")
- "Search LinkedIn" → browser_control(task="Go to linkedin.com, search for 'AI Engineer' jobs, show first 5 results")
- "Check my Gmail" → browser_control(task="Go to gmail.com and summarize my unread emails")

The user will see the browser actions in real-time.
```

---

## Testing

### Test 1: Simple Navigation
```
Task: "Go to google.com and search for 'Anthropic'"

Expected:
1. browser_navigate to google.com
2. browser_snapshot → sees search box
3. browser_type "Anthropic" in search
4. browser_press_key Enter
5. browser_snapshot → sees results
6. Done: "Searched for Anthropic, showing results"
```

### Test 2: Multi-Step with Login Wall
```
Task: "Go to twitter.com and post 'Testing Margot'"

Expected:
1. browser_navigate to twitter.com
2. browser_snapshot → sees login page (not logged in)
3. Recognize login needed, click "Sign in"
4. browser_snapshot → sees login form
5. ... handle login
6. browser_snapshot → sees home feed
7. browser_click on compose
8. browser_type the message
9. browser_click post
10. Done: "Posted 'Testing Margot' to Twitter"
```

### Test 3: Error Recovery
```
Task: "Go to fakesitethatdoesntexist123.com"

Expected:
1. browser_navigate to the URL
2. browser_snapshot → error page or connection failed
3. cannot_complete: "Site does not exist or is unreachable"
```

### Test 4: LinkedIn Job Search (Original Issue)
```
Task: "Go to linkedin.com, click Jobs, search for 'junior AI engineer'"

Expected:
1. browser_navigate to linkedin.com
2. browser_snapshot → sees page (maybe login, maybe home)
3. Handle login if needed
4. browser_click on Jobs
5. browser_snapshot → sees jobs page
6. browser_type in search field
7. browser_press_key Enter
8. browser_snapshot → sees results
9. Done: "Found jobs for 'junior AI engineer' on LinkedIn"
```

---

## Integration Checklist

### Backend
- [ ] Create `app/services/browser_control/agent.py`
- [ ] Create `app/services/browser_control/prompts.py`
- [ ] Create `app/mcp/tools/browser_control.py`
- [ ] Update tool router to include `browser_control`
- [ ] Update coordinator system prompt

### Frontend
- [ ] Update "Browser" button to use `browser_control` tool
- [ ] Show step-by-step progress (via on_step callback)
- [ ] Display current URL and action in UI

### Testing
- [ ] Simple navigation works
- [ ] Multi-step tasks work
- [ ] Login walls handled gracefully
- [ ] Errors reported clearly

---

## Comparison: Before vs After

| Scenario | Before (Direct Tools) | After (Browser Agent) |
|----------|----------------------|----------------------|
| "Go to X and post Y" | Plans all steps blindly, fails at login | Observes each step, handles login |
| "Search LinkedIn for jobs" | Gets confused after navigation | Adapts to what it sees |
| Unexpected modal appears | Stuck, doesn't know what to do | Sees modal, dismisses or handles it |
| Tool refusal | "I don't have browser access" | Uses browser_control naturally |
| Error on page | Continues with stale plan | Sees error, reports or recovers |

---

## Cost Analysis

| Component | Cost |
|-----------|------|
| Reasoning per step (Grok 4.1) | ~$0.001 |
| Playwright tools | ~$0 |
| **Total for 20-step task** | **~$0.02** |

Still much cheaper than Mac Agent's vision-based approach ($0.20-0.60).

---

## Future Enhancements

1. **Screenshot fallback** - If accessibility tree is unclear, take screenshot and use vision
2. **Credential management** - Secure storage for site passwords
3. **Workflow recording** - Learn from user demonstrations
4. **Parallel tabs** - Handle multiple tabs for complex workflows

---

## Files Created/Modified

**New files:**
- `app/services/browser_control/agent.py` - Browser Agent class
- `app/services/browser_control/prompts.py` - System prompt
- `app/mcp/tools/browser_control.py` - Tool definition

**Modified files:**
- `app/mcp/tool_router.py` - Add browser_control routing
- Coordinator system prompt - Add browser_control documentation
