# MAC-001: Core Control Loop (Claude Computer Use)

**Status:** 🟡 In Progress (90%)  
**Priority:** P0 - Critical Path  
**Effort:** 3-4 days  
**Dependencies:** None  

---

## Objective

Implement the Mac Agent - a vision-based control loop that enables Margot to control native macOS applications using Claude's Computer Use API.

## When to Use Mac Agent

| Use Mac Agent For | Use Browser Tools Instead |
|-------------------|--------------------------|
| Finder operations | Any website |
| Messages app (texting) | Gmail, web email |
| System Preferences | Web-based settings |
| Figma (desktop app) | Figma (web version) |
| Native macOS apps | Web applications |
| Apps without APIs | Services with APIs |

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                       MAC AGENT                              │
│                  (Claude Computer Use)                       │
│                                                              │
│  ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐  │
│  │Screenshot│───▶│ Claude  │───▶│ Parse   │───▶│ Execute │  │
│  │  Capture │    │ Vision  │    │ Action  │    │PyAutoGUI│  │
│  └─────────┘    └─────────┘    └─────────┘    └─────────┘  │
│       ▲                                            │        │
│       │              tool_result                   │        │
│       └────────────(with new screenshot)───────────┘        │
│                                                              │
│                   Loop until task complete                   │
└─────────────────────────────────────────────────────────────┘
```

## Key Insight: Conversation Loop

Claude Computer Use requires a **conversation with tool_result feedback**:

```
Step 1: User sends task + screenshot
        Claude returns: tool_use "click (100, 200)"
        
Step 2: Execute click, capture NEW screenshot
        Send tool_result with new screenshot
        Claude returns: tool_use "type 'hello'"
        
Step 3: Execute type, capture NEW screenshot  
        Send tool_result with new screenshot
        Claude returns: "Task complete"
```

**Claude must see the result of each action to decide what's next.**

---

## Implementation

### File Structure

```
margot-backend/app/services/mac_control/
├── __init__.py
├── agent.py          # Main control loop
├── vision.py         # Claude Computer Use API
├── executor.py       # PyAutoGUI wrapper
└── prompts.py        # System prompts
```

### 1. Vision Layer (`vision.py`)

```python
"""
Claude Computer Use integration for Mac control.
"""

import os
import logging
import anthropic
from .prompts import MAC_AGENT_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class ClaudeComputerUse:
    """
    Vision model using Claude's computer-use capability.
    
    IMPORTANT: Maintains conversation state across calls.
    Call reset() at the start of each new task.
    """

    def __init__(self):
        self.client = anthropic.Anthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY")
        )
        self.model = "claude-sonnet-4-5-20250929"
        self.messages = []
        self.last_tool_use_id = None

    def reset(self):
        """Reset conversation state. Call at start of each new task."""
        self.messages = []
        self.last_tool_use_id = None

    async def get_action(
        self,
        screenshot_b64: str,
        task: str,
        screen_width: int = 1920,
        screen_height: int = 1080
    ) -> dict:
        """
        Analyze screenshot and determine next action.
        
        Maintains conversation state - sends tool_result after first call.
        """
        if not self.messages:
            # First turn: send task + screenshot
            self.messages.append({
                "role": "user",
                "content": [
                    {"type": "text", "text": f"Task: {task}"},
                    {"type": "image", "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": screenshot_b64
                    }}
                ]
            })
        else:
            # Subsequent turns: send tool_result with new screenshot
            self.messages.append({
                "role": "user",
                "content": [{
                    "type": "tool_result",
                    "tool_use_id": self.last_tool_use_id,
                    "content": [{"type": "image", "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": screenshot_b64
                    }}]
                }]
            })

        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=1024,
            system=MAC_AGENT_SYSTEM_PROMPT,
            tools=[{
                "type": "computer_20250124",
                "name": "computer",
                "display_width_px": screen_width,
                "display_height_px": screen_height,
                "display_number": 1,
            }],
            messages=self.messages,
            betas=["computer-use-2025-01-24"]
        )

        # Add response to conversation history
        self.messages.append({
            "role": "assistant",
            "content": [self._block_to_dict(b) for b in response.content]
        })

        # Track tool_use_id for next tool_result
        for block in response.content:
            if block.type == "tool_use":
                self.last_tool_use_id = block.id
                break

        return self._parse_response(response)

    def _block_to_dict(self, block) -> dict:
        """Convert response block to serializable dict."""
        if block.type == "text":
            return {"type": "text", "text": block.text}
        elif block.type == "tool_use":
            return {
                "type": "tool_use",
                "id": block.id,
                "name": block.name,
                "input": block.input
            }
        return {"type": block.type}

    def _parse_response(self, response) -> dict:
        """Parse Claude's response into action dict."""
        # Look for tool_use blocks
        for block in response.content:
            if block.type == "tool_use" and block.name == "computer":
                return self._map_action(block.input)

        # No tool_use - check for completion
        if response.stop_reason == "end_turn":
            text = "".join(b.text for b in response.content if b.type == "text")
            return {"action": "done", "result": text[:200]}

        return {"action": "wait", "duration": 0.5}

    def _map_action(self, tool_input: dict) -> dict:
        """Map Claude's tool actions to our format."""
        action_type = tool_input.get("action")
        
        mapping = {
            "left_click": "click",
            "right_click": "right_click",
            "double_click": "double_click",
            "mouse_move": "move",
            "type": "type",
            "key": "key",
            "scroll": "scroll",
            "screenshot": "wait",
        }
        
        return {
            "action": mapping.get(action_type, action_type),
            "coordinate": tool_input.get("coordinate"),
            "text": tool_input.get("text"),
            "key": tool_input.get("key"),
            **tool_input
        }
```

### 2. Executor Layer (`executor.py`)

```python
"""
PyAutoGUI wrapper for executing actions on macOS.
"""

import pyautogui
import base64
import io
import logging
from PIL import ImageGrab

logger = logging.getLogger(__name__)

pyautogui.FAILSAFE = True  # Move mouse to corner to abort
pyautogui.PAUSE = 0.1


class MacExecutor:
    """Executes actions on the user's Mac."""

    def __init__(self):
        self.screen_width, self.screen_height = pyautogui.size()

    def screenshot(self) -> str:
        """Capture screen as base64 PNG."""
        img = ImageGrab.grab()
        
        # Resize if too large
        max_dim = 1920
        if img.width > max_dim or img.height > max_dim:
            ratio = min(max_dim / img.width, max_dim / img.height)
            img = img.resize((int(img.width * ratio), int(img.height * ratio)))
        
        buffer = io.BytesIO()
        img.save(buffer, format='PNG', optimize=True)
        return base64.b64encode(buffer.getvalue()).decode()

    def execute(self, action: dict) -> dict:
        """Execute an action."""
        action_type = action.get("action")

        try:
            if action_type == "click":
                x, y = action["coordinate"]
                pyautogui.click(x, y)
                
            elif action_type == "double_click":
                x, y = action["coordinate"]
                pyautogui.doubleClick(x, y)
                
            elif action_type == "type":
                pyautogui.write(action["text"], interval=0.02)
                
            elif action_type == "key":
                pyautogui.press(action["key"])
                
            elif action_type == "scroll":
                pyautogui.scroll(action.get("amount", -3))
                
            elif action_type == "move":
                x, y = action["coordinate"]
                pyautogui.moveTo(x, y, duration=0.2)
                
            elif action_type in ("wait", "done"):
                pass

            return {"success": True}

        except Exception as e:
            logger.error(f"Action failed: {e}")
            return {"success": False, "error": str(e)}
```

### 3. Agent Loop (`agent.py`)

```python
"""
Mac Agent - controls native macOS applications.
"""

import asyncio
import logging
from typing import Callable, Optional
from .vision import ClaudeComputerUse
from .executor import MacExecutor

logger = logging.getLogger(__name__)


class MacAgent:
    """Agent that controls native Mac applications."""

    def __init__(self, max_steps: int = 30, step_delay: float = 0.5):
        self.vision = ClaudeComputerUse()
        self.executor = MacExecutor()
        self.max_steps = max_steps
        self.step_delay = step_delay

    async def run(
        self,
        task: str,
        on_step: Optional[Callable] = None
    ) -> dict:
        """Execute a task by controlling the Mac."""
        self.vision.reset()

        for step in range(self.max_steps):
            # 1. Capture screenshot
            screenshot = self.executor.screenshot()

            # 2. Get action from Claude
            action = await self.vision.get_action(
                screenshot_b64=screenshot,
                task=task,
                screen_width=self.executor.screen_width,
                screen_height=self.executor.screen_height
            )

            # 3. Report progress
            if on_step:
                await on_step({"step": step + 1, "action": action})

            # 4. Check for completion
            if action.get("action") == "done":
                return {"success": True, "result": action.get("result"), "steps": step + 1}

            # 5. Execute action
            self.executor.execute(action)

            # 6. Wait for UI to update
            await asyncio.sleep(self.step_delay)

        return {"success": False, "result": "Max steps reached", "steps": self.max_steps}


# Convenience function
async def mac_control(task: str) -> dict:
    """Control the Mac to complete a task."""
    agent = MacAgent()
    return await agent.run(task)
```

---

## Coordinator Integration

The Coordinator invokes Mac Agent as a tool:

```python
# In Coordinator's tool definitions
{
    "name": "mac_control",
    "description": "Control native Mac applications (Finder, Messages, System Preferences, etc.). Use for tasks that require interacting with desktop apps that don't run in a browser.",
    "parameters": {
        "task": {
            "type": "string",
            "description": "What to do, e.g., 'Open Messages and send hi to John'"
        }
    }
}
```

---

## Testing

```bash
cd /Users/user/Desktop/Margot/margot/margot-backend
source .venv/bin/activate

python -c "
import asyncio
from app.services.mac_control.agent import mac_control

async def test():
    # Simple test
    result = await mac_control('Open Calculator and compute 2 + 2')
    print(result)

asyncio.run(test())
"
```

**Success criteria:**
- [ ] Actions progress (not repeating)
- [ ] Calculator opens
- [ ] Numbers are typed
- [ ] Result displayed
- [ ] Task completes in <10 steps

---

## Current Status

- [x] Basic structure implemented
- [x] Screenshot capture working
- [x] Claude API integration
- [x] PyAutoGUI execution
- [ ] **FIX: Conversation loop (tool_result feedback)** ← Current blocker
- [ ] Test with Calculator
- [ ] Test with Messages
- [ ] Test with Finder

---

## Cost

| Model | Input | Output |
|-------|-------|--------|
| Claude Sonnet 4.5 | $3/M | $15/M |

Estimated: ~$0.20-0.60 per 20-step task (vision-heavy)

---

## Dependencies

```bash
pip install anthropic pyautogui pillow pyobjc-framework-Quartz
```

Add to `.env`:
```
ANTHROPIC_API_KEY=sk-ant-...
```
