# BROWSER-009: Latency Optimization

**Priority**: Medium-High  
**Branch**: `browser-skills`  
**Estimated Effort**: 1-2 hours  
**Dependencies**: BROWSER-007, BROWSER-008

---

## Summary

Each browser action step has ~3-5 seconds of overhead from fixed sleeps and sequential operations. For a 10-step task, this adds 30-50 seconds of unnecessary latency. This ticket optimizes the execution loop without sacrificing reliability.

---

## Current Latency Stack (Per Step)

| Phase | Time | Location |
|-------|------|----------|
| LLM action decision | ~1-2s | `_get_action_for_step()` |
| State capture (before) | ~0.5s | `verifier.capture_state()` - sequential |
| Tool execution | varies | `_execute_tool()` |
| **Fixed sleep (navigate/click)** | **1.5s** | `agent.py:386` |
| **Fixed sleep (other tools)** | **0.5s** | `agent.py:389` |
| **Verification wait** | **0.5s** | `verification.py:81` |
| State capture (after) | ~0.5s | `verifier.capture_state()` - sequential |

**Total overhead per step: ~3-5 seconds**  
**10-step task overhead: ~30-50 seconds**

---

## Optimization 1: Remove Redundant Fixed Sleeps

**File**: `agent.py` lines 385-389

### Problem
```python
# Wait for page to update
if tool_name in ["browser_navigate", "browser_click"]:
    await asyncio.sleep(1.5)
elif tool_name and tool_name not in self.internal_tool_names:
    await asyncio.sleep(0.5)
```

The verification layer already has a 0.5s wait. Playwright MCP also waits internally for actions to complete. These sleeps are redundant.

### Solution
Remove fixed sleeps entirely. The verification layer's wait is sufficient.

```python
# REMOVED: Fixed sleeps - verification layer handles timing
# The verify_action() method already waits 0.5s before checking state
# Playwright MCP also waits for action completion internally
```

**Savings**: ~1.5s per navigate/click, ~0.5s per other action

---

## Optimization 2: Parallel State Capture

**File**: `verification.py` - `capture_state()` method

### Current (Sequential)
```python
async def capture_state(self) -> dict:
    snapshot = await self._get_snapshot()
    url = await self._get_current_url()
    tab_count = await self._get_tab_count()
    # ...
```

### Optimized (Parallel)
```python
async def capture_state(self) -> dict:
    """Capture current page state for comparison."""
    # Parallel fetch - all three are independent operations
    snapshot, url, tab_count = await asyncio.gather(
        self._get_snapshot(),
        self._get_current_url(),
        self._get_tab_count()
    )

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

**Savings**: ~0.25-0.5s per state capture (2 captures per step = ~0.5-1s total)

---

## Optimization 3: Reduce Verification Wait

**File**: `verification.py` line 81

### Current
```python
# Wait for page to potentially update
await asyncio.sleep(0.5)
```

### Optimized
```python
# Brief wait for page to settle (Playwright already waits for action completion)
await asyncio.sleep(0.2)
```

**Savings**: ~0.3s per step

---

## Optimization 4: Skip Verification for Low-Risk Actions

**File**: `agent.py` - action execution block

### Problem
Every browser action goes through full verification, even when unnecessary:
- `browser_type` into an already-focused field
- `browser_press_key` for simple keys (Tab, Escape)
- Sequential actions where previous step verified focus

### Solution
Add fast-path for low-risk actions:

```python
# Define low-risk actions that don't need full verification
LOW_RISK_ACTIONS = {
    "browser_type",      # Typing into focused field
    "browser_press_key", # Key presses (except Enter/Return which may submit)
    "browser_scroll",    # Scrolling
}

SUBMIT_KEYS = {"Enter", "Return", "NumpadEnter"}

# In execution loop, after tool execution:
if result.get("success"):
    # Check if this is a low-risk action
    is_low_risk = tool_name in LOW_RISK_ACTIONS
    is_submit_key = (
        tool_name == "browser_press_key" and 
        tool_params.get("key") in SUBMIT_KEYS
    )
    
    if is_low_risk and not is_submit_key:
        # Skip full verification for low-risk actions
        print(f"[BROWSER] ✓ Low-risk action complete (skipping verification)")
        self.loop_detector.record_action(action, current_url, current_step_index)
    else:
        # Full verification for high-risk actions
        verification = await self.verifier.verify_action(...)
```

**Savings**: ~1-1.5s per type/scroll action (skip verification entirely)

---

## Optimization 5: Smart Wait with `browser_wait_for`

**File**: `agent.py` - For navigation actions only

### Problem
Fixed 1.5s sleep after navigation doesn't account for actual page load time. Fast pages wait too long, slow pages might not wait long enough.

### Solution (Optional - More Complex)
For navigation specifically, use `browser_wait_for` to wait for page content:

```python
if tool_name == "browser_navigate":
    # Wait for page to be interactive instead of fixed sleep
    try:
        await self.playwright.call_tool("browser_wait_for", {
            "text": "",  # Any content
            "timeout": 5000  # Max 5 seconds
        })
    except:
        pass  # Timeout is fine, page may be slow
```

**Note**: This is more complex and may not be needed if removing fixed sleeps works well.

---

## Implementation Order

1. **Remove fixed sleeps** (biggest win, lowest risk)
2. **Parallel state capture** (easy, no risk)
3. **Reduce verification wait** (easy, low risk)
4. **Skip verification for low-risk actions** (medium complexity)
5. **Smart wait** (optional, only if needed)

---

## Expected Savings

| Optimization | Per-Step Savings | 10-Step Task |
|--------------|------------------|--------------|
| Remove fixed sleeps | ~1.0-1.5s | ~10-15s |
| Parallel state capture | ~0.5s | ~5s |
| Reduce verification wait | ~0.3s | ~3s |
| Skip low-risk verification | ~1s (some steps) | ~3-5s |
| **Total** | **~2-3s** | **~20-30s** |

---

## Testing Plan

### Test 1: Twitter Post (Simple Task)
```
Before: Measure total execution time
After: Should be 20-30s faster
Verify: Post still appears correctly
```

### Test 2: Google Docs Sonnet (Complex Task)
```
Before: ~3+ minutes (from logs)
After: Should be under 2 minutes
Verify: Document created with correct content
```

### Test 3: LinkedIn Job Search
```
Before: Measure time
After: Compare
Verify: Search results load correctly
```

### Test 4: Slow Page (Edge Case)
```
Task: Navigate to a known slow site
Verify: Doesn't fail due to reduced wait times
```

---

## Files to Modify

| File | Changes |
|------|---------|
| `agent.py` | Remove lines 385-389 (fixed sleeps), add LOW_RISK_ACTIONS bypass |
| `verification.py` | Parallel `asyncio.gather` in `capture_state()`, reduce sleep to 0.2s |

---

## Rollback Plan

If reduced waits cause failures on slow sites:
1. Add back 0.3s minimum wait (not 1.5s)
2. Or implement smart wait with `browser_wait_for`

---

## Success Criteria

1. ✅ 10-step task completes 20+ seconds faster
2. ✅ No regression on existing working tasks
3. ✅ No increase in verification failures
4. ✅ Loop detection still works correctly
