# DRV3-018: Increase Round 2 Cross-Pollination Timeout

## Problem

Round 2 cross-pollination consistently times out for all agents, even those that completed Round 1 successfully.

**Evidence from logs:**
```
WARNING:app.services.deep_research_v2.cross_pollination:[ROUND2] Agent 1 timed out
WARNING:app.services.deep_research_v2.cross_pollination:[ROUND2] Agent 2 timed out
WARNING:app.services.deep_research_v2.cross_pollination:[ROUND2] Agent 4 timed out
WARNING:app.services.deep_research_v2.report_merger:[MERGER] Agent 1 Round 2 failed: Timeout
WARNING:app.services.deep_research_v2.report_merger:[MERGER] Agent 2 Round 2 failed: Timeout
WARNING:app.services.deep_research_v2.report_merger:[MERGER] Agent 4 Round 2 failed: Timeout
```

Agents 1 and 2 completed their reports successfully but still timed out in Round 2.

## Root Cause (per Codex analysis)

Round 2 uses a **hard 30-second timeout** per agent:

```python
# In cross_pollination.py
result = await asyncio.wait_for(
    agent.cross_reference_search(...),
    timeout=30  # Fixed 30 second cap
)
```

Cross-reference searches involve:
1. Reading other agents' findings
2. Generating cross-pollination queries
3. Executing additional searches
4. Processing results

30 seconds is insufficient when:
- LLM calls take 5-15 seconds each
- Search tools have their own latency
- Multiple cross-reference queries needed

## Solution

1. Increase the Round 2 timeout from 30s to 90s
2. Make it configurable via config
3. Optionally: Make Round 2 skippable if time budget is exhausted

## Implementation

### File: `margot-backend/app/services/deep_research_v2/config.py`

**Add/update Round 2 timeout config:**

```python
# Current (if exists):
"round2_timeout_seconds": 30,

# New:
"round2_timeout_seconds": 90,  # Increased from 30s to 90s
```

### File: `margot-backend/app/services/deep_research_v2/cross_pollination.py`

**Use config for timeout:**

```python
async def run_cross_pollination(
    agents: List[ResearcherAgent],
    config: DeepResearchConfig
) -> dict:
    
    round2_timeout = config.get("round2_timeout_seconds", 90)  # Default 90s
    
    results = {}
    for agent in agents:
        try:
            result = await asyncio.wait_for(
                agent.cross_reference_search(...),
                timeout=round2_timeout  # Use config value
            )
            results[agent.agent_id] = result
            
        except asyncio.TimeoutError:
            logger.warning(
                f"[ROUND2] Agent {agent.agent_id} timed out after {round2_timeout}s"
            )
            results[agent.agent_id] = {"status": "timeout", "timeout_seconds": round2_timeout}
    
    return results
```

### Optional: Time-Budget-Aware Round 2

If you want Round 2 to be smarter about remaining time:

```python
async def run_cross_pollination(
    agents: List[ResearcherAgent],
    config: DeepResearchConfig,
    total_elapsed: float,
    total_budget: float
) -> dict:
    
    remaining_time = total_budget - total_elapsed
    
    # Skip Round 2 entirely if less than 60s remaining
    if remaining_time < 60:
        logger.warning(
            f"[ROUND2] Skipping cross-pollination - only {remaining_time:.1f}s remaining"
        )
        return {"skipped": True, "reason": "insufficient_time"}
    
    # Use minimum of configured timeout and remaining time
    round2_timeout = min(
        config.get("round2_timeout_seconds", 90),
        remaining_time - 30  # Leave 30s buffer for synthesis
    )
    
    logger.info(f"[ROUND2] Starting with {round2_timeout:.1f}s timeout")
    # ... rest of implementation
```

## Expected Behavior After Fix

**With 90s timeout:**
```
[ROUND2] Starting cross-pollination (90s timeout per agent)
[ROUND2] Agent 1 completed in 45.2s
[ROUND2] Agent 2 completed in 52.1s
[ROUND2] Agent 4 completed in 38.7s
```

**With time-budget awareness:**
```
[ROUND2] Starting with 75.3s timeout (based on remaining budget)
[ROUND2] Agent 1 completed in 45.2s
```

Or if time is exhausted:
```
[ROUND2] Skipping cross-pollination - only 25.0s remaining
```

## Test Cases

1. **Sufficient time** - Round 2 completes within 90s
2. **Slow cross-reference** - Times out at 90s (not 30s)
3. **Time budget exhausted** - Round 2 skipped gracefully
4. **Config override** - Custom timeout value respected

## Acceptance Criteria

- [ ] Round 2 timeout increased from 30s to 90s
- [ ] Timeout is configurable via config
- [ ] Timeout logged clearly when it occurs
- [ ] (Optional) Round 2 skipped if insufficient time remaining

## Effort

~15 minutes (basic), ~30 minutes (with time-budget awareness)

## Priority

**Medium** - Round 2 improves quality but research completes without it

## Files to Modify

- `margot-backend/app/services/deep_research_v2/config.py` - Add/update timeout config
- `margot-backend/app/services/deep_research_v2/cross_pollination.py` - Use config, improve logging

## Rollback

Set `round2_timeout_seconds: 30` to restore original behavior.

## Notes

Round 2 cross-pollination is a quality enhancement, not critical path. If timing remains problematic, consider:
1. Making Round 2 optional via config
2. Running Round 2 in parallel with synthesis prep
3. Reducing cross-reference query count
