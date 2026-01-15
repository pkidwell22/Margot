# BROWSER-014: Visual Click Assistant (Claude Vision Integration)

**Status**: ⚠️ SUPERSEDED by BROWSER-018 - See BROWSER-018-visual-fallback-integration.md for implementation ticket  
**Priority**: Critical  
**Parent Ticket**: BROWSER-011 (LinkedIn Job Application)  
**Estimated Effort**: 3-4 hours

---

## Problem Statement

The browser agent frequently gets stuck when trying to click UI elements like LinkedIn's "Easy Apply" button because:

1. **Accessibility snapshot limitations**: The text-based snapshot may not capture the button correctly
2. **Dynamic content**: LinkedIn's UI elements may have dynamic IDs/classes
3. **Visual ambiguity**: Multiple similar elements (Apply vs Easy Apply vs external Apply)

The agent loops trying `browser_click` with various element descriptions but fails to locate/click the target.

---

## Solution: Visual Click Assistant

Use Claude's vision capabilities as a **specialist helper** for visually identifying and clicking UI elements.

```
Browser Agent (Grok 4.1 Fast - text-based)
    │
    │ "I need to click the Easy Apply button but can't find it"
    │
    ▼
Visual Click Assistant (Claude claude-sonnet-4-20250514 - vision)
    │
    ├─ Takes screenshot via browser_screenshot
    ├─ Sends to Claude with "Click the Easy Apply button"
    ├─ Claude returns element description OR coordinates
    │
    ▼
Browser Agent
    │
    └─ Executes browser_click with Claude's guidance
```

---

## Architecture

### Option A: Element Description Mode (Preferred)

Claude identifies the **exact text/description** to use with `browser_click`:

```python
async def visual_identify_element(
    screenshot_base64: str,
    target_description: str
) -> Dict[str, Any]:
    """
    Use Claude vision to identify element for clicking.
    
    Returns:
        {
            "element_text": "Easy Apply",  # Exact text for browser_click
            "element_type": "button",
            "confidence": 0.95,
            "fallback_selector": "button[aria-label='Easy Apply']"  # CSS if text fails
        }
    """
```

### Option B: Coordinate Mode (Fallback)

Claude returns coordinates, we use JavaScript to click:

```python
async def visual_click_at_coordinates(
    screenshot_base64: str,
    target_description: str
) -> Dict[str, Any]:
    """
    Use Claude vision to get click coordinates.
    
    Returns:
        {
            "x": 1245,
            "y": 432,
            "confidence": 0.95
        }
    """
    
# Then execute via JavaScript evaluation
await playwright.call_tool("browser_evaluate", {
    "expression": f"document.elementFromPoint({x}, {y}).click()"
})
```

---

## Implementation

### Phase 1: Visual Click Service

Create `/margot-backend/app/services/browser_control/visual_click.py`:

```python
"""
Visual Click Assistant - Claude Vision integration for browser agent.

Uses Claude's vision capabilities to identify and click UI elements
when accessibility snapshots fail to capture them properly.
"""

import base64
import logging
import os
from typing import Dict, Any, Optional, Tuple

from anthropic import AsyncAnthropic

logger = logging.getLogger(__name__)


class VisualClickAssistant:
    """
    Claude Vision-powered click assistant for browser automation.
    
    Helps the browser agent click elements that are:
    - Not in accessibility snapshot
    - Ambiguously described
    - Visually identifiable but text-unclear
    """
    
    def __init__(self):
        self.client = AsyncAnthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY")
        )
        self.model = "claude-sonnet-4-20250514"  # Vision capable, fast
        self.max_tokens = 500
    
    async def identify_element(
        self,
        screenshot_base64: str,
        target_description: str,
        context: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Identify an element for clicking using vision.
        
        Args:
            screenshot_base64: Base64 encoded screenshot
            target_description: What we want to click (e.g., "Easy Apply button")
            context: Optional additional context (e.g., "on LinkedIn job page")
            
        Returns:
            Dict with element identification info
        """
        
        system_prompt = """You are a browser automation assistant helping to click UI elements.

Given a screenshot, identify the target element and provide:
1. The EXACT text visible on/in the element (for text-based clicking)
2. A CSS selector if you can determine it
3. Confidence level (high/medium/low)

If there are multiple similar elements, identify the most likely target.

Respond with JSON only:
{
    "found": true/false,
    "element_text": "exact button/link text",
    "element_type": "button/link/div/input",
    "aria_label": "aria-label if visible",
    "css_selector_hint": "best guess CSS selector",
    "confidence": "high/medium/low",
    "notes": "any relevant observations"
}"""

        user_content = [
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
                "text": f"Find this element to click: {target_description}"
                       + (f"\nContext: {context}" if context else "")
            }
        ]
        
        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": user_content}]
            )
            
            content = response.content[0].text.strip()
            
            # Parse JSON response
            import json
            result = json.loads(content)
            
            logger.info(
                f"[VISUAL-CLICK] Identified element: {result.get('element_text')} "
                f"(confidence: {result.get('confidence')})"
            )
            
            return result
            
        except Exception as e:
            logger.error(f"[VISUAL-CLICK] Failed to identify element: {e}")
            return {
                "found": False,
                "error": str(e)
            }
    
    async def get_click_coordinates(
        self,
        screenshot_base64: str,
        target_description: str,
        viewport_size: Tuple[int, int] = (1920, 1080)
    ) -> Dict[str, Any]:
        """
        Get exact coordinates to click using vision.
        
        Use this as fallback when element-based clicking fails.
        
        Args:
            screenshot_base64: Base64 encoded screenshot
            target_description: What to click
            viewport_size: Browser viewport dimensions for coordinate scaling
            
        Returns:
            Dict with x, y coordinates
        """
        
        system_prompt = f"""You are a browser automation assistant.

Given a screenshot, find the target element and return the EXACT pixel coordinates to click.

The screenshot represents a viewport of {viewport_size[0]}x{viewport_size[1]} pixels.
Return the CENTER coordinates of the target element.

Respond with JSON only:
{{
    "found": true/false,
    "x": pixel_x_coordinate,
    "y": pixel_y_coordinate,
    "confidence": "high/medium/low",
    "element_description": "what you found"
}}"""

        user_content = [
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
                "text": f"Find and return coordinates for: {target_description}"
            }
        ]
        
        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=300,
                system=system_prompt,
                messages=[{"role": "user", "content": user_content}]
            )
            
            content = response.content[0].text.strip()
            import json
            result = json.loads(content)
            
            if result.get("found"):
                logger.info(
                    f"[VISUAL-CLICK] Found coordinates: ({result['x']}, {result['y']}) "
                    f"for '{result.get('element_description')}'"
                )
            
            return result
            
        except Exception as e:
            logger.error(f"[VISUAL-CLICK] Failed to get coordinates: {e}")
            return {
                "found": False,
                "error": str(e)
            }
```

### Phase 2: Integration with Browser Agent

Add internal tool and integration:

```python
# In tools.py - Add new internal tool
{
    "type": "function",
    "function": {
        "name": "visual_click",
        "description": """Use Claude's vision to click an element that's hard to find.

Use this when:
- browser_click keeps failing
- The element isn't in the accessibility snapshot
- You need to click something visually identifiable but text-unclear

Examples:
- "Easy Apply button" on LinkedIn
- Blue "Apply" button vs grey "Apply" text
- Icon buttons without text labels""",
        "parameters": {
            "type": "object",
            "properties": {
                "target": {
                    "type": "string",
                    "description": "Description of what to click (e.g., 'Easy Apply button')"
                },
                "context": {
                    "type": "string",
                    "description": "Optional context (e.g., 'on LinkedIn job listing')"
                }
            },
            "required": ["target"]
        }
    }
}
```

```python
# In tools.py - execute_internal_tool
async def execute_internal_tool(
    tool_name: str,
    arguments: Dict[str, Any],
    playwright: PlaywrightMCPClient,
    **kwargs
) -> str:
    # ... existing tools ...
    
    elif tool_name == "visual_click":
        from app.services.browser_control.visual_click import VisualClickAssistant
        
        # Take screenshot
        screenshot_result = await playwright.call_tool("browser_screenshot", {})
        if not screenshot_result.get("success"):
            return "Failed to take screenshot for visual click"
        
        # Extract base64 from result
        screenshot_base64 = extract_base64_from_result(screenshot_result["content"])
        
        # Use visual assistant to identify element
        assistant = VisualClickAssistant()
        result = await assistant.identify_element(
            screenshot_base64=screenshot_base64,
            target_description=arguments.get("target"),
            context=arguments.get("context")
        )
        
        if not result.get("found"):
            return f"Could not find element: {arguments.get('target')}"
        
        # Try clicking with identified element text
        element_text = result.get("element_text")
        click_result = await playwright.call_tool("browser_click", {
            "element": element_text
        })
        
        if click_result.get("success"):
            return f"Successfully clicked '{element_text}' (identified by vision)"
        
        # Fallback: Try coordinate clicking
        coords = await assistant.get_click_coordinates(
            screenshot_base64=screenshot_base64,
            target_description=arguments.get("target")
        )
        
        if coords.get("found"):
            # Use JavaScript to click at coordinates
            js_click = await playwright.call_tool("browser_evaluate", {
                "expression": f"""
                    (function() {{
                        const element = document.elementFromPoint({coords['x']}, {coords['y']});
                        if (element) {{
                            element.click();
                            return 'Clicked: ' + element.tagName + ' ' + (element.textContent || '').substring(0, 50);
                        }}
                        return 'No element at coordinates';
                    }})()
                """
            })
            return f"Clicked at coordinates ({coords['x']}, {coords['y']}): {js_click.get('content', 'unknown')}"
        
        return f"Could not click element: {arguments.get('target')}"
```

### Phase 3: LinkedIn Skill Update

Update the LinkedIn skill to use visual_click for Apply buttons:

```markdown
## Clicking Apply Buttons

LinkedIn's Apply buttons can be tricky for accessibility-based clicking.

### Recommended Approach

1. **First try**: Standard browser_click
   ```
   browser_click element="Easy Apply"
   ```

2. **If that fails**: Use visual_click
   ```
   visual_click target="Easy Apply button" context="LinkedIn job listing"
   ```

3. **Visual click advantages**:
   - Can distinguish "Easy Apply" (blue) from "Apply" (external)
   - Handles dynamic element IDs
   - Works when accessibility snapshot is incomplete

### Known Issue Patterns

| Problem | Solution |
|---------|----------|
| "Easy Apply" not found | Use visual_click |
| Clicks wrong Apply | Add context: "blue Easy Apply button, not grey" |
| Button behind overlay | Scroll or wait first |
```

---

## Automatic Fallback Pattern

The browser agent can automatically escalate to visual_click:

```python
# In agent.py - after browser_click fails

async def _execute_with_visual_fallback(
    self,
    element_description: str,
    max_attempts: int = 2
) -> Dict[str, Any]:
    """
    Try browser_click, fall back to visual_click if needed.
    """
    # Attempt 1: Standard browser_click
    result = await self.playwright.call_tool("browser_click", {
        "element": element_description
    })
    
    if result.get("success"):
        return result
    
    logger.warning(
        f"[BROWSER] Standard click failed for '{element_description}', "
        f"trying visual_click"
    )
    
    # Attempt 2: Visual click
    visual_result = await execute_internal_tool(
        "visual_click",
        {"target": element_description},
        self.playwright
    )
    
    return {
        "success": "Successfully clicked" in visual_result,
        "content": visual_result,
        "method": "visual_click"
    }
```

---

## Cost Analysis

| Component | Model | Tokens | Cost |
|-----------|-------|--------|------|
| Element identification | claude-sonnet-4 | ~1500 (image) + 200 | ~$0.01 |
| Coordinate fallback | claude-sonnet-4 | ~1500 (image) + 100 | ~$0.008 |

**Per visual click**: ~$0.01-0.02
**10 job applications** (1-2 visual clicks each): ~$0.20

Negligible cost for solving a blocking reliability issue.

---

## Testing Plan

### Unit Tests
1. `VisualClickAssistant.identify_element()` with mock screenshots
2. `VisualClickAssistant.get_click_coordinates()` accuracy
3. Fallback chain: browser_click → visual_click → coordinate click

### Integration Tests
1. Click LinkedIn Easy Apply button
2. Click dynamic button (changes ID)
3. Click icon-only button
4. Click button behind tooltip (should fail gracefully)

### Manual Validation
1. Apply to 5 jobs on LinkedIn
2. Track visual_click usage
3. Measure success rate before/after

---

## Success Criteria

1. **Reliability**: Easy Apply click success rate >95% (currently ~50%)
2. **Speed**: Visual click adds <3 seconds per use
3. **Cost**: <$0.02 per visual click
4. **Fallback works**: Coordinate clicking succeeds when element clicking fails

---

## Files to Create/Modify

| File | Action | Description |
|------|--------|-------------|
| `visual_click.py` | CREATE | Visual click assistant service |
| `tools.py` | MODIFY | Add visual_click internal tool |
| `agent.py` | MODIFY | Add visual fallback pattern |
| `linkedin_jobs.md` | MODIFY | Document visual_click usage |

---

## Dependencies

- `anthropic` Python package
- `ANTHROPIC_API_KEY` environment variable
- `browser_screenshot` tool (already available)
- `browser_evaluate` tool (for coordinate clicking)

---

## Future Enhancements

1. **Caching**: Cache visual identifications for repeated elements
2. **Learning**: Store successful visual→element mappings in memory
3. **Multi-element**: "Click all Easy Apply buttons" batch mode
4. **Verification**: After clicking, verify the expected change occurred
