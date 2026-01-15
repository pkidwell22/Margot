# BROWSER-018: Visual Click Assistant - Automatic Fallback Integration

**Status**: Ready for Implementation  
**Priority**: Critical  
**Depends On**: BROWSER-014 (creates the service), this ticket integrates it  
**Estimated Effort**: 4-5 hours

---

## Problem Statement

The Ralph Loop browser agent gets stuck on LinkedIn Easy Apply because:

1. **gpt-4o-mini clicks wrong elements**: Accessibility tree includes promotional elements like "Reactivate Premium: 50% Off" that distract the model
2. **Form fields hard to identify**: Model can't distinguish empty vs filled fields reliably  
3. **Loop detection triggers repeatedly**: Agent tries the same action 10+ times before giving up

**What Didn't Work** (from session 2026-01-13):
- Switching to Grok 4.1 Fast: Broke everything
- Regex filtering for Premium content: Patterns don't match YAML-like snapshot format
- Prompt changes: Never tested, reverted with everything else

**Current State**: Ralph Loop works with gpt-4o-mini but fails on ~50% of LinkedIn Easy Apply forms

---

## Solution: Automatic Visual Escalation

When text-based clicking fails repeatedly, automatically escalate to Claude Vision:

```
┌─────────────────────────────────────────────────────────────────┐
│                         RalphLoop                                │
│                                                                  │
│  1. Text-based click attempt (gpt-4o-mini)                      │
│           │                                                      │
│           ├─ Success → continue loop                            │
│           │                                                      │
│           └─ Fail + loop_detected (same_action 3x)              │
│                    │                                             │
│                    ▼                                             │
│  2. Visual Click Assistant (Claude Sonnet) ◄── NEW              │
│           │                                                      │
│           ├─ Take browser_screenshot                            │
│           ├─ Send to Claude Vision with target description      │
│           ├─ Get: element_text, aria_label, OR coordinates      │
│           │                                                      │
│           └─ Retry browser_click with Vision's guidance         │
│                    │                                             │
│                    ├─ Success → continue loop                   │
│                    │                                             │
│                    └─ Fail → blacklist element, continue        │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Architecture

### New File: `visual_click.py`

Location: `/margot-backend/app/services/browser_control/visual_click.py`

```python
"""
Visual Click Assistant - Claude Vision integration for browser agent.

Activated when text-based clicking fails repeatedly.
Uses Claude's vision capabilities to identify elements visually.
"""

import base64
import json
import logging
import os
from typing import Dict, Any, Optional, Tuple

from anthropic import AsyncAnthropic

logger = logging.getLogger(__name__)


class VisualClickAssistant:
    """
    Claude Vision-powered click assistant for browser automation.
    
    Triggered automatically when:
    - Loop detection fires (same_action 3x)
    - Text-based browser_click keeps failing
    """
    
    def __init__(self):
        self.client = AsyncAnthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY")
        )
        self.model = "claude-sonnet-4-20250514"
        self.max_tokens = 500
    
    async def identify_element(
        self,
        screenshot_base64: str,
        target_description: str,
        failed_attempts: list[str] = None
    ) -> Dict[str, Any]:
        """
        Identify an element for clicking using vision.
        
        Args:
            screenshot_base64: Base64 encoded screenshot (PNG)
            target_description: What we want to click (e.g., "Next button")
            failed_attempts: List of element descriptions that already failed
            
        Returns:
            {
                "found": True/False,
                "element_text": "exact text on element",
                "aria_label": "aria-label if visible",
                "confidence": "high/medium/low",
                "reasoning": "why this is the right element",
                "coordinates": {"x": 123, "y": 456}  # Fallback if text unclear
            }
        """
        
        failed_section = ""
        if failed_attempts:
            failed_list = "\n".join(f"- {a}" for a in failed_attempts)
            failed_section = f"""

IMPORTANT: These element descriptions already failed - DO NOT suggest them:
{failed_list}

Look for alternative elements that achieve the same goal."""

        system_prompt = f"""You are a browser automation assistant helping to click UI elements.

Given a screenshot, identify the target element and provide PRECISE information for clicking it.

REQUIREMENTS:
1. Find the EXACT text visible on/near the element
2. If it's a button, provide the button text exactly as shown
3. If text is unclear, provide pixel coordinates (x, y) of the element's center
4. Account for LinkedIn's UI patterns (modals, forms, promotional overlays)

AVOID:
- Promotional elements ("Premium", "Upgrade", "Reactivate")
- Elements outside the active modal/dialog
- Already-clicked or disabled elements
{failed_section}
Respond with JSON only:
{{
    "found": true/false,
    "element_text": "exact button/link text",
    "aria_label": "aria-label if present",
    "element_type": "button/link/input/checkbox",
    "confidence": "high/medium/low",
    "reasoning": "why this element matches the target",
    "coordinates": {{"x": 123, "y": 456}}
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
                "text": f"Find this element to click: {target_description}"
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
            
            # Strip markdown code blocks if present
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            
            result = json.loads(content)
            
            logger.info(
                f"[VISUAL-CLICK] Identified: {result.get('element_text')} "
                f"(confidence: {result.get('confidence')})"
            )
            
            return result
            
        except Exception as e:
            logger.error(f"[VISUAL-CLICK] Failed: {e}")
            return {"found": False, "error": str(e)}


# Singleton instance
_visual_assistant: Optional[VisualClickAssistant] = None

def get_visual_assistant() -> VisualClickAssistant:
    global _visual_assistant
    if _visual_assistant is None:
        _visual_assistant = VisualClickAssistant()
    return _visual_assistant
```

### Modify: `ralph_loop.py`

Add visual escalation to `_execute_with_verification`:

```python
# At top of file, add import
from .visual_click import get_visual_assistant

# In RalphLoop class, add tracking
class RalphLoop:
    def __init__(self, ...):
        # ... existing init ...
        self.failed_click_attempts: list[str] = []  # Track what we've tried
        self.visual_assist_used = False  # Track if we've escalated this iteration

# Modify _execute_with_verification to add visual fallback
async def _execute_with_verification(self, action: str, params: dict, snapshot: str = ""):
    """
    Execute action with verification AND visual fallback.
    """
    # ... existing code until loop detection ...

    loop_info = self.loop_detector.check_for_loop()
    if loop_info:
        logger.warning(f"[RALPH] Loop detected: {loop_info.get('recommendation')}")

        # BROWSER-018: Visual escalation when loop detected
        if action == "browser_click" and not self.visual_assist_used:
            self.visual_assist_used = True  # Only try once per iteration
            
            element_desc = params.get("element", "unknown element")
            self.failed_click_attempts.append(element_desc)
            
            visual_result = await self._try_visual_click(
                target=element_desc,
                failed_attempts=self.failed_click_attempts
            )
            
            if visual_result.get("success"):
                logger.info(f"[RALPH] Visual fallback succeeded!")
                # Reset loop detector since we made progress
                self.loop_detector.reset()
                self.visual_assist_used = False
                return
        
        # ... existing blacklisting code ...


async def _try_visual_click(
    self,
    target: str,
    failed_attempts: list[str]
) -> Dict[str, Any]:
    """
    Attempt visual-guided click when text-based clicking fails.
    
    1. Take screenshot
    2. Ask Claude Vision to identify element
    3. Click using Vision's guidance
    """
    try:
        # Take screenshot
        screenshot_result = await self.playwright.call_tool("browser_screenshot", {})
        if not screenshot_result.get("success"):
            return {"success": False, "error": "Failed to take screenshot"}
        
        # Extract base64 from result
        screenshot_base64 = self._extract_screenshot_base64(screenshot_result)
        if not screenshot_base64:
            return {"success": False, "error": "Could not extract screenshot data"}
        
        # Ask Claude Vision
        assistant = get_visual_assistant()
        result = await assistant.identify_element(
            screenshot_base64=screenshot_base64,
            target_description=target,
            failed_attempts=failed_attempts
        )
        
        if not result.get("found"):
            return {"success": False, "error": f"Vision could not find: {target}"}
        
        logger.info(f"[RALPH] Vision identified: {result}")
        
        # Try clicking with Vision's element text
        if result.get("element_text"):
            click_result = await self.playwright.call_tool("browser_click", {
                "element": result["element_text"]
            })
            if click_result.get("success"):
                return {"success": True, "method": "element_text"}
        
        # Fallback: Coordinate clicking
        if result.get("coordinates"):
            coords = result["coordinates"]
            js_result = await self.playwright.call_tool("browser_evaluate", {
                "expression": f"""
                    (function() {{
                        const el = document.elementFromPoint({coords['x']}, {coords['y']});
                        if (el) {{
                            el.click();
                            return 'Clicked: ' + el.tagName;
                        }}
                        return 'No element at coords';
                    }})()
                """
            })
            return {"success": True, "method": "coordinates", "result": js_result}
        
        return {"success": False, "error": "Vision found element but click failed"}
        
    except Exception as e:
        logger.error(f"[RALPH] Visual click failed: {e}")
        return {"success": False, "error": str(e)}


def _extract_screenshot_base64(self, screenshot_result: dict) -> Optional[str]:
    """Extract base64 data from screenshot result."""
    content = screenshot_result.get("content", "")
    
    # Handle different result formats
    if isinstance(content, dict) and "data" in content:
        return content["data"]
    
    if isinstance(content, str):
        # Look for base64 data
        if "base64," in content:
            return content.split("base64,")[1]
        # Might be raw base64
        if len(content) > 100 and "/" not in content:
            return content
    
    return None
```

---

## Cost Analysis

| Component | Model | Tokens | Cost per Call |
|-----------|-------|--------|---------------|
| Normal iteration | gpt-4o-mini | ~2000 | ~$0.0003 |
| Visual escalation | claude-sonnet-4 | ~1500 (image) + 300 | ~$0.008 |

**Expected Usage**:
- 10 job applications
- ~50% need visual assistance (problematic forms)
- 1-2 visual calls per problematic form
- **Total visual cost**: ~$0.04-0.08 per 10 applications

This is negligible cost for fixing a 50% failure rate.

---

## Environment Setup

Requires `ANTHROPIC_API_KEY` in `.env`:

```bash
# Already in .env.example, ensure it's set
ANTHROPIC_API_KEY=sk-ant-...
```

Add to requirements.txt (if not present):
```
anthropic>=0.18.0
```

---

## Testing Plan

### Unit Tests

1. `VisualClickAssistant.identify_element()`:
   - Mock screenshot, verify JSON parsing
   - Test with failed_attempts parameter
   - Handle API errors gracefully

2. `RalphLoop._try_visual_click()`:
   - Mock Playwright screenshot
   - Mock Claude Vision response
   - Verify coordinate fallback works

### Integration Tests

1. **LinkedIn Easy Apply - Form Step**:
   - Navigate to job with multi-step form
   - Intentionally break text-based click
   - Verify visual escalation triggers
   - Confirm form proceeds

2. **Premium Avoidance**:
   - Capture page with "Reactivate Premium" visible
   - Ask Vision to find "Next" button
   - Verify it doesn't select Premium

### Manual Validation

1. Apply to 10 jobs with browser control
2. Track:
   - How many trigger visual escalation
   - Success rate before/after
   - Time added per visual call

---

## Success Criteria

| Metric | Before | After |
|--------|--------|-------|
| Easy Apply success rate | ~50% | >90% |
| Average attempts before success | 8-10 | 3-5 |
| "Premium click" errors | Common | Eliminated |
| Cost per 10 applications | ~$0.10 | ~$0.15 |

---

## Files to Create/Modify

| File | Action | Description |
|------|--------|-------------|
| `visual_click.py` | CREATE | Visual click assistant service |
| `ralph_loop.py` | MODIFY | Add visual escalation path |
| `.env.example` | MODIFY | Document ANTHROPIC_API_KEY |
| `requirements.txt` | MODIFY | Add anthropic SDK |

---

## Rollback Plan

If visual escalation causes issues:
1. Set `ENABLE_VISUAL_FALLBACK = False` in ralph_loop.py
2. The existing text-based flow continues unchanged
3. No changes to the core loop logic needed

---

## Future Enhancements (not in scope)

1. **Caching**: Store successful visual→element mappings
2. **Learning**: Extract patterns from successful visual clicks
3. **Batch mode**: Handle multiple elements in one Vision call
4. **Form filling**: Use Vision to identify empty fields
