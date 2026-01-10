# BROWSER-008: Reliability Layer Fixes

**Priority**: High  
**Branch**: `browser-skills`  
**Estimated Effort**: 2-3 hours  
**Dependencies**: BROWSER-007 (already implemented)

---

## Summary

The reliability layers added in BROWSER-007 (ActionVerifier, LoopDetector, FallbackStrategy) have three gaps discovered during the Google Docs sonnet task:

1. **Loop detection triggers but doesn't act** - `same_url` loops detected but ignored
2. **Verification too strict for focus actions** - Clicking text fields marked as "failed"
3. **No tab awareness** - New tabs not detected or switched to

The agent's *reasoning* is correct, but the mechanical verification layer blocks valid actions.

---

## Problem Evidence

### Google Docs Task Failure Log
```
Step 7/8: Click into the blank main document body area
[BROWSER] Action not verified: Click on 'Document content' had no visible effect
[BROWSER] ⚠ Loop detected: same_url (10x)
[BROWSER] Step 7/8: Click into the blank main document body area  ← Still trying!
```

The loop detector saw `same_url 10x` but the agent kept clicking because:
- Only `same_action` triggers forced completion
- Click verification failed (page 99% similar = "no effect")
- Agent retried infinitely

---

## Fix 1: Handle `same_url` and `same_step` Loops

**File**: `agent.py` lines 211-225

### Current Code
```python
if loop_info["type"] == "same_action" and self.step_tracker.get_attempts(current_step_index) >= self.max_retries_per_step:
    # Force step completion and move on
    logger.warning(f"[BROWSER] Forcing step {current_step_index + 1} complete after loop")
    # ...
```

### New Code
```python
# Check if ANY loop type should force completion
should_force_complete = False
force_reason = ""

if loop_info["type"] == "same_action":
    if self.step_tracker.get_attempts(current_step_index) >= self.max_retries_per_step:
        should_force_complete = True
        force_reason = f"same action repeated {loop_info['count']}x"

elif loop_info["type"] == "same_url":
    if loop_info["count"] >= 10:  # Higher threshold for URL loops
        should_force_complete = True
        force_reason = f"stuck on same URL for {loop_info['count']} iterations"

elif loop_info["type"] == "same_step":
    if loop_info["count"] >= self.max_retries_per_step + 2:  # Allow extra attempts
        should_force_complete = True
        force_reason = f"step attempted {loop_info['count']}x without completion"

if should_force_complete:
    logger.warning(f"[BROWSER] Forcing step {current_step_index + 1} complete: {force_reason}")
    print(f"[BROWSER] ⚠ Forcing step complete: {force_reason}")
    self.step_tracker.mark_complete(current_step_index)
    completed_steps.append({
        "index": current_step_index,
        "description": step_desc,
        "forced": True,
        "force_reason": force_reason
    })
    current_step_index += 1
    self.fallback_strategy.reset()
    retry_count = 0
    continue
```

---

## Fix 2: Soften Verification for Focus/Input Actions

**File**: `verification.py` - `_verify_click()` method

### Problem
Clicking a text field, textarea, or content-editable div to place the cursor doesn't change the DOM. The verifier sees "99% similar" and returns `verified: False`.

### Solution
Add element-type awareness. If clicking an input field and no error occurred, assume success.

### New Helper Method
```python
def _is_input_element(self, element_desc: str) -> bool:
    """Check if element description suggests an input/focus target."""
    input_indicators = [
        'input', 'field', 'textarea', 'textbox', 'text box',
        'search', 'edit', 'content', 'body', 'document',
        'contenteditable', 'editor', 'compose', 'write',
        'title', 'name', 'email', 'password', 'username'
    ]
    element_lower = element_desc.lower()
    return any(indicator in element_lower for indicator in input_indicators)
```

### Updated `_verify_click()` Method
```python
async def _verify_click(
    self,
    params: dict,
    state_before: dict,
    state_after: dict,
    url_changed: bool,
    content_changed: bool
) -> dict:
    """Verify click had an effect."""
    element_desc = params.get("element", params.get("ref", "unknown"))

    if url_changed:
        return {
            "verified": True,
            "changed": True,
            "details": f"Click on '{element_desc}' triggered navigation to {state_after['url']}",
            "new_url": state_after["url"]
        }

    if content_changed:
        similarity = self._content_similarity(
            state_before["snapshot"][:5000] if state_before["snapshot"] else "",
            state_after["snapshot"][:5000] if state_after["snapshot"] else ""
        )

        if similarity < 0.95:  # Significant change
            return {
                "verified": True,
                "changed": True,
                "details": f"Click on '{element_desc}' changed page content ({int((1-similarity)*100)}% different)",
                "new_url": state_after["url"]
            }

    # NEW: For input/focus elements, assume success if no error
    # Clicking a text field doesn't change the DOM, it just places cursor
    if self._is_input_element(element_desc):
        return {
            "verified": True,
            "changed": False,  # Acknowledge no visible change
            "details": f"Click on input element '{element_desc}' assumed successful (focus action)",
            "new_url": state_after["url"],
            "assumed": True  # Flag that this was assumed, not proven
        }

    # Only mark as failed for non-input elements with no change
    if not content_changed:
        return {
            "verified": False,
            "changed": False,
            "details": f"Click on '{element_desc}' had no visible effect",
            "new_url": state_after["url"],
            "recommendation": "Click had no effect. Try pressing Enter key or finding alternative element"
        }

    # Minimal change on non-input element
    return {
        "verified": False,
        "changed": False,
        "details": f"Click on '{element_desc}' had minimal effect (page {int(similarity*100)}% similar)",
        "new_url": state_after["url"],
        "recommendation": "Click may not have worked. Try: 1) Press Enter instead, 2) Click different element, 3) Scroll to make element visible"
    }
```

---

## Fix 3: Tab Awareness and Switching

**File**: `verification.py` - Add tab tracking

### Problem
When clicking "Google Docs" in Drive opens a new tab, the verifier:
1. Doesn't detect a new tab opened
2. Checks the old Drive tab for changes
3. Reports "click had no effect" when actually a new doc opened

### Solution
Track tab count before/after actions. If new tab detected, switch to it.

### New `capture_state()` Method
```python
async def capture_state(self) -> dict:
    """Capture current page state for comparison."""
    snapshot = await self._get_snapshot()
    url = await self._get_current_url()
    tab_count = await self._get_tab_count()

    state = {
        "url": url,
        "snapshot": snapshot,
        "snapshot_hash": hash(snapshot[:5000]) if snapshot else None,
        "tab_count": tab_count
    }

    self._last_snapshot = snapshot
    self._last_url = url
    self._last_tab_count = tab_count

    return state
```

### New Helper Methods
```python
async def _get_tab_count(self) -> int:
    """Get number of open tabs."""
    try:
        result = await self.playwright.call_tool("browser_tab_list", {})
        if result.get("success"):
            content = result.get("content", "")
            # Count tab entries (format: "• [tab_id] url")
            return content.count("• ")
    except Exception:
        pass
    return 1

async def _switch_to_newest_tab(self) -> bool:
    """Switch to the most recently opened tab."""
    try:
        result = await self.playwright.call_tool("browser_tab_list", {})
        if result.get("success"):
            content = result.get("content", "")
            # Extract tab IDs - last one is newest
            import re
            tab_ids = re.findall(r'• \[([^\]]+)\]', content)
            if tab_ids:
                newest = tab_ids[-1]
                switch_result = await self.playwright.call_tool(
                    "browser_tab_select", 
                    {"tab_id": newest}
                )
                return switch_result.get("success", False)
    except Exception as e:
        logger.warning(f"Failed to switch tabs: {e}")
    return False
```

### Updated `verify_action()` - Add Tab Check
```python
async def verify_action(
    self,
    action_type: str,
    params: dict,
    state_before: dict,
    expected_outcome: dict = None
) -> dict:
    # Wait for page to potentially update
    await asyncio.sleep(0.5)

    state_after = await self.capture_state()

    # NEW: Check if a new tab was opened
    tab_opened = state_after.get("tab_count", 1) > state_before.get("tab_count", 1)
    
    if tab_opened:
        logger.info("[BROWSER] New tab detected, switching to it")
        switched = await self._switch_to_newest_tab()
        if switched:
            await asyncio.sleep(0.5)
            # Re-capture state from new tab
            state_after = await self.capture_state()

    url_changed = state_before["url"] != state_after["url"]
    content_changed = state_before["snapshot_hash"] != state_after["snapshot_hash"]

    # Rest of verification logic...
```

### Updated `_verify_click()` - Handle Tab Opens
```python
# Add to _verify_click, after url_changed check:

# Check if click opened a new tab
if state_after.get("tab_count", 1) > state_before.get("tab_count", 1):
    return {
        "verified": True,
        "changed": True,
        "details": f"Click on '{element_desc}' opened new tab: {state_after['url']}",
        "new_url": state_after["url"],
        "new_tab": True
    }
```

---

## Testing Plan

### Test 1: Same URL Loop Handling
```
Task: "Go to Google Docs and click in the document body"
Expected: After 10 failed clicks, force step complete and proceed to typing
```

### Test 2: Focus Action Verification
```
Task: "Click in the search box on Google"
Expected: Click on search input marked as verified (focus action assumed successful)
```

### Test 3: New Tab Detection
```
Task: "Go to Google Drive, click New, click Google Docs"
Expected: After clicking Google Docs, detect new tab, switch to it, verify success
```

### Test 4: Full Google Docs Sonnet Task
```
Task: "Create a new Google Doc called 'Test' and write 'Hello World'"
Expected: Complete without infinite loops, all steps verified or appropriately forced
```

---

## Files to Modify

| File | Changes |
|------|---------|
| `agent.py` | Lines 211-225: Expand loop handling to all loop types |
| `verification.py` | Add `_is_input_element()`, update `_verify_click()`, add tab tracking methods, update `capture_state()` and `verify_action()` |

---

## Success Criteria

1. ✅ `same_url` loops (10+ iterations) trigger forced step completion
2. ✅ Clicking text fields/inputs marks as verified (focus assumed)
3. ✅ New tabs automatically detected and switched to
4. ✅ Google Docs sonnet task completes successfully
5. ✅ No regression on working tasks (Twitter post, LinkedIn notifications)

---

## Notes

- The `assumed: True` flag on focus action verification lets us track when we're guessing vs. proving success
- Tab switching should be conservative - only switch if count increased AND we're in a click action
- Consider adding a `max_forced_steps` limit to prevent forcing through an entire broken task
