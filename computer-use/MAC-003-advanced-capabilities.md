# MAC-003: Advanced Mac Agent Capabilities

**Status:** 🔴 Not Started  
**Priority:** P2 - Medium  
**Effort:** Ongoing  
**Dependencies:** MAC-001 (core loop), MAC-002 (safety)

---

## Objective

Enhance Mac Agent with advanced capabilities for better accuracy, speed, and automation power.

## Scope

These enhancements are **Mac Agent only** - they don't apply to Browser Tools (Playwright handles this differently).

---

## Capability Roadmap

| Capability | Benefit | Effort | Priority |
|------------|---------|--------|----------|
| **3A: Accessibility API** | Direct UI element access, no guessing | 2-3 days | High |
| **3B: Workflow Recording** | Learn from user demonstrations | 3-4 days | Medium |
| **3C: Procedural Memory** | Remember successful workflows | 1-2 days | Medium |
| **3D: Enhanced Perception** | OCR fallback, better coordinate detection | 2-3 days | Low |

---

## 3A: macOS Accessibility API Integration

### Problem
Claude's vision model sometimes misidentifies coordinates or misses UI elements.

### Solution
Use macOS Accessibility API to get **exact** element positions and properties.

```python
"""
macOS Accessibility API integration for precise UI element access.
"""

import Quartz
from ApplicationServices import (
    AXUIElementCreateSystemWide,
    AXUIElementCopyAttributeValue,
    AXUIElementCopyElementAtPosition
)


class AccessibilityHelper:
    """Access UI elements via macOS Accessibility API."""
    
    def __init__(self):
        self.system_wide = AXUIElementCreateSystemWide()
    
    def get_element_at_position(self, x: int, y: int) -> dict:
        """Get UI element info at screen coordinates."""
        element = AXUIElementCopyElementAtPosition(
            self.system_wide, x, y, None
        )
        if element:
            return {
                "role": self._get_attribute(element, "AXRole"),
                "title": self._get_attribute(element, "AXTitle"),
                "value": self._get_attribute(element, "AXValue"),
                "position": self._get_attribute(element, "AXPosition"),
                "size": self._get_attribute(element, "AXSize"),
            }
        return None
    
    def find_element_by_text(self, text: str, app_name: str = None) -> dict:
        """Find clickable element containing text."""
        # Traverse UI hierarchy to find element
        # Returns element position for clicking
        pass
    
    def get_focused_app_elements(self) -> list[dict]:
        """Get all interactive elements in focused app."""
        # Build element tree
        # Useful for Claude to understand available actions
        pass
```

### Hybrid Approach
1. Claude analyzes screenshot (visual understanding)
2. Accessibility API verifies element positions
3. If mismatch, trust Accessibility API for coordinates

---

## 3B: Workflow Recording

### Problem
Complex workflows are error-prone when Claude guesses each step.

### Solution
Record user performing the workflow, replay with variations.

```python
"""
Record and replay user workflows.
"""

from pynput import mouse, keyboard
from dataclasses import dataclass
from datetime import datetime


@dataclass
class RecordedAction:
    timestamp: datetime
    action_type: str  # click, type, key, scroll
    coordinates: tuple[int, int] | None
    text: str | None
    key: str | None
    screenshot_b64: str  # For context


class WorkflowRecorder:
    """Records user actions for later replay."""
    
    def __init__(self):
        self.actions: list[RecordedAction] = []
        self.recording = False
    
    def start_recording(self):
        """Start capturing user actions."""
        self.recording = True
        self.actions = []
        
        # Set up listeners
        self.mouse_listener = mouse.Listener(
            on_click=self._on_click,
            on_scroll=self._on_scroll
        )
        self.keyboard_listener = keyboard.Listener(
            on_press=self._on_key
        )
        
        self.mouse_listener.start()
        self.keyboard_listener.start()
    
    def stop_recording(self) -> list[RecordedAction]:
        """Stop recording and return actions."""
        self.recording = False
        self.mouse_listener.stop()
        self.keyboard_listener.stop()
        return self.actions
    
    def _on_click(self, x, y, button, pressed):
        if pressed and self.recording:
            self.actions.append(RecordedAction(
                timestamp=datetime.now(),
                action_type="click",
                coordinates=(x, y),
                text=None,
                key=None,
                screenshot_b64=self._capture_screenshot()
            ))


class WorkflowPlayer:
    """Replays recorded workflows with adaptation."""
    
    async def replay(
        self, 
        workflow: list[RecordedAction],
        adapt: bool = True
    ):
        """
        Replay workflow.
        
        If adapt=True, use Claude to verify each step matches
        expected state before executing.
        """
        for action in workflow:
            if adapt:
                # Show Claude the recorded screenshot and current screenshot
                # Ask if we're in the right state
                # Adapt coordinates if UI has shifted
                pass
            
            # Execute action
            self.executor.execute(action)
```

### Use Case
```
User: "Record me filing an expense report"
[User demonstrates: Open app → New report → Fill form → Submit]

Later:
User: "File this receipt as an expense"
[Margot replays workflow with the new receipt]
```

---

## 3C: Procedural Memory

### Problem
Margot forgets successful workflows between sessions.

### Solution
Store successful action sequences in procedural memory (PostgreSQL).

```python
"""
Procedural memory for learned workflows.
"""

from dataclasses import dataclass


@dataclass
class LearnedProcedure:
    name: str
    trigger_description: str  # When to use this
    steps: list[dict]  # Action sequence
    success_count: int
    last_used: datetime
    avg_steps: float


class ProceduralMemory:
    """Stores and retrieves learned procedures."""
    
    async def store_success(
        self, 
        task: str, 
        actions: list[dict]
    ):
        """Store successful task completion."""
        # Extract procedure pattern
        # Generalize (remove specific text, keep structure)
        # Store in database
        pass
    
    async def find_similar(self, task: str) -> LearnedProcedure | None:
        """Find a similar procedure we've done before."""
        # Semantic search over stored procedures
        # Return best match if confidence > threshold
        pass
    
    async def get_procedure_hint(self, task: str) -> str:
        """Get hint for Claude based on past successes."""
        procedure = await self.find_similar(task)
        if procedure:
            return f"""
            I've done similar tasks before. Here's what worked:
            {self._format_steps(procedure.steps)}
            
            Adapt as needed for the current situation.
            """
        return ""
```

### Integration
Before Mac Agent starts, check procedural memory:
```python
async def run(self, task: str):
    # Check if we've done this before
    hint = await self.procedural_memory.get_procedure_hint(task)
    if hint:
        # Include in system prompt to guide Claude
        self.system_prompt += hint
    
    # ... rest of control loop
```

---

## 3D: Enhanced Perception

### Problem
Vision model struggles with:
- Small text
- Similar-looking buttons
- Partially obscured elements

### Solution
Multiple perception strategies with fallbacks.

```python
"""
Enhanced perception with OCR and multi-scale analysis.
"""

import pytesseract
from PIL import Image


class EnhancedPerception:
    """Multiple strategies for understanding screen content."""
    
    async def analyze_screenshot(self, screenshot: Image) -> dict:
        """Comprehensive screenshot analysis."""
        
        return {
            "vision_analysis": await self._claude_analysis(screenshot),
            "ocr_text": self._extract_text(screenshot),
            "ui_elements": self._detect_ui_elements(screenshot),
            "clickable_regions": self._find_clickable(screenshot),
        }
    
    def _extract_text(self, screenshot: Image) -> list[dict]:
        """OCR text extraction with positions."""
        data = pytesseract.image_to_data(
            screenshot, 
            output_type=pytesseract.Output.DICT
        )
        
        results = []
        for i, text in enumerate(data['text']):
            if text.strip():
                results.append({
                    "text": text,
                    "x": data['left'][i],
                    "y": data['top'][i],
                    "width": data['width'][i],
                    "height": data['height'][i],
                    "confidence": data['conf'][i]
                })
        return results
    
    def _find_clickable(self, screenshot: Image) -> list[dict]:
        """Detect buttons, links, input fields via CV."""
        # Use edge detection + color analysis
        # Find rectangular regions that look clickable
        pass
    
    def find_text_on_screen(self, target: str) -> tuple[int, int] | None:
        """Find exact coordinates of text on screen."""
        ocr_results = self._extract_text(self.capture_screenshot())
        
        for result in ocr_results:
            if target.lower() in result['text'].lower():
                # Return center of text region
                cx = result['x'] + result['width'] // 2
                cy = result['y'] + result['height'] // 2
                return (cx, cy)
        
        return None
```

### Fallback Chain
1. Claude identifies "click Submit button"
2. If Claude's coordinates seem wrong, try:
   - OCR search for "Submit"
   - Accessibility API search for button with "Submit"
   - UI element detection for button-shaped regions

---

## Implementation Priority

### Phase 1 (With MAC-001)
- Basic OCR fallback for text search
- Accessibility API for coordinate verification

### Phase 2 (After MAC-002)
- Procedural memory integration
- Workflow recording (beta)

### Phase 3 (Future)
- Full workflow recording/replay
- ML-based UI element detection

---

## Success Criteria

- [ ] Accessibility API returns element positions
- [ ] OCR can find text on screen
- [ ] Successful workflows stored in memory
- [ ] Past procedures speed up similar tasks
- [ ] Coordinate accuracy improves from 80% to 95%

---

## Dependencies

```bash
pip install pytesseract pynput pyobjc-framework-ApplicationServices
brew install tesseract
```

Note: Accessibility API requires Screen Recording permission in System Preferences.
