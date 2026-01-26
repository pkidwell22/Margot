# DRV3-012: Increase Timeouts & Save Partial Progress

## Priority: P0 (Blocking Issue)

## Problem Statement

Research agents are timing out before completing their reports, causing ALL collected searches and sources to be discarded. Users see "0 searches, 0 sources, 0 words" even though agents were actively researching.

**Evidence from logs:**
```
WARNING:app.services.deep_research_v2.main_orchestrator:[MAIN_ORCH] Agent agent_1 timed out
WARNING:app.services.deep_research_v2.main_orchestrator:[MAIN_ORCH] Agent agent_2 timed out
WARNING:app.services.deep_research_v2.main_orchestrator:[MAIN_ORCH] Agent agent_3 timed out
WARNING:app.services.deep_research_v2.main_orchestrator:[MAIN_ORCH] Agent agent_4 timed out
```

**Current timeout configuration:**
- `per_agent_timeout_seconds`: 180 (3 minutes)
- `max_total_time_seconds`: 360 (6 minutes)

**Why current timeouts are insufficient:**
1. 5-12 web searches × 2-5 seconds each = 10-60 seconds
2. Worker compression for each result = 10-30 seconds
3. Source following (DRV3-008) = 10-20 seconds
4. DRV3-011b forced tool call attempt = 10-30 seconds
5. Validation + repair loops (DRV3-004) = 20-60 seconds
6. Final report generation = 15-30 seconds

**Total realistic time needed: 75-230 seconds minimum**, often more with slow LLM responses.

## Solution

### Part 1: Increase Timeouts

Update `config.py` with more generous timeouts:

```python
# Timing - increased for quality over latency
"max_total_time_seconds": 900,      # 15 minutes max (was 360)
"per_agent_timeout_seconds": 480,   # 8 minutes per agent (was 180)
```

Rationale:
- 8 minutes per agent allows thorough research + validation + repairs
- 15 minutes total accommodates 4 parallel agents + synthesis + essay generation
- Users prefer complete results over fast incomplete ones

### Part 2: Save Partial Progress on Timeout

When an agent times out, instead of creating an empty placeholder, save whatever progress was made.

**Current behavior (bad):**
```python
except asyncio.TimeoutError:
    logger.warning(f"[MAIN_ORCH] Agent {agent_key} timed out")
    return self._create_failed_report(agent, "Timeout"), agent.collected_images
```

`_create_failed_report` returns zeros - all searches/sources discarded.

**New behavior (good):**
```python
except asyncio.TimeoutError:
    logger.warning(f"[MAIN_ORCH] Agent {agent_key} timed out")
    return self._create_partial_report(agent, "Timeout - partial results"), agent.collected_images
```

## Implementation

### File 1: `config.py`

**Location:** `margot-backend/app/services/deep_research_v2/config.py`

**Change:** Update timing configuration (around line 105-107)

```python
# Timing - increased for quality over latency
"max_total_time_seconds": 900,      # 15 minutes max
"per_agent_timeout_seconds": 480,   # 8 minutes per agent
```

### File 2: `main_orchestrator.py`

**Location:** `margot-backend/app/services/deep_research_v2/main_orchestrator.py`

**Change 1:** Update timeout handler in `_execute_round_1` (around line 710-715)

```python
except asyncio.TimeoutError:
    logger.warning(f"[MAIN_ORCH] Agent {agent_key} timed out after {timeout}s")
    if agent_key in state.agents:
        state.agents[agent_key].status = AgentStatus.ERROR
        state.agents[agent_key].error = "Timeout - partial results saved"
    # Save partial progress instead of empty placeholder
    return self._create_partial_report(agent, "Timeout"), agent.collected_images
```

**Change 2:** Add new method `_create_partial_report` (after `_create_failed_report`)

```python
def _create_partial_report(self, agent, error: str) -> ResearchReport:
    """
    Create a report with partial results from a timed-out agent.
    
    Preserves all searches performed, sources found, and any findings
    that were extracted before the timeout occurred.
    """
    # Get sources from registry if available, otherwise from agent
    sources = []
    if hasattr(agent, 'source_registry') and agent.source_registry:
        registered = agent.source_registry.get_sources_by_agent(agent.agent_id)
        sources = [
            Source(
                url=s.url,
                title=s.title,
                credibility_tier=s.credibility_tier,
                credibility_rationale=s.credibility_notes,
                relevance_score=s.relevance_score,
            )
            for s in registered
        ]
    elif hasattr(agent, 'sources_found'):
        sources = agent.sources_found
    
    # Build partial report content
    searches_count = len(agent.searches_performed) if hasattr(agent, 'searches_performed') else 0
    sources_count = len(sources)
    
    # Create a summary of what was found
    raw_report = f"""# Partial Report: {agent.angle.title}

## Status
**Research interrupted due to timeout.** Partial results preserved below.

## Research Progress
- Searches completed: {searches_count}
- Sources found: {sources_count}
- Criticism search: {'Yes' if agent.criticism_search_completed else 'No'}

## Sources Found
"""
    
    # Add source list
    for i, source in enumerate(sources[:20], 1):  # Limit to 20 sources
        tier = source.credibility_tier if hasattr(source, 'credibility_tier') else 'Unknown'
        raw_report += f"{i}. [{source.title}]({source.url}) - Tier {tier}\n"
    
    if len(sources) > 20:
        raw_report += f"\n... and {len(sources) - 20} more sources\n"
    
    raw_report += f"\n## Note\nThis agent timed out before completing its analysis. The sources above were collected and may be useful for the synthesis.\n"
    
    # Calculate word count
    word_count = len(raw_report.split())
    
    return ResearchReport(
        agent_id=agent.agent_id,
        agent_model=agent.config.model,
        angle_title=agent.angle.title,
        angle_description=agent.angle.description,
        title=f"Partial Report: {agent.angle.title}",
        executive_summary=f"Research timed out after collecting {sources_count} sources from {searches_count} searches. Partial results preserved.",
        key_questions=agent.angle.key_questions if hasattr(agent.angle, 'key_questions') else [],
        findings=[],  # No findings extracted yet
        contradictions=[],
        information_gaps=["Research incomplete due to timeout"],
        novel_insights=[],
        sources=sources,
        word_count=word_count,
        searches_performed=searches_count,
        criticism_search_completed=agent.criticism_search_completed if hasattr(agent, 'criticism_search_completed') else False,
        execution_time_seconds=agent.config.timeout_seconds,  # Used full timeout
        raw_report=raw_report,
        validation_failures=[error],
    )
```

### File 3: `researcher_agent.py`

**Location:** `margot-backend/app/services/deep_research_v2/researcher_agent.py`

**Change:** Update the internal timeout check in `research()` method (around line 1430)

Find this block:
```python
# Check timeout
elapsed = time.time() - start_time
if elapsed > self.config.timeout_seconds:
    logger.warning(
        f"[AGENT-{self.agent_id}] Timeout reached ({elapsed:.1f}s)"
    )
    break
```

Update to:
```python
# Check timeout
elapsed = time.time() - start_time
if elapsed > self.config.timeout_seconds:
    logger.warning(
        f"[AGENT-{self.agent_id}] Timeout reached ({elapsed:.1f}s), "
        f"preserving {len(self.searches_performed)} searches, "
        f"{len(self.sources_found)} sources"
    )
    break
```

## Testing

1. Run deep research with a complex query
2. Verify agents have sufficient time to complete
3. If timeout does occur, verify:
   - Searches count is preserved (not 0)
   - Sources count is preserved (not 0)
   - Partial report contains source list
   - Synthesis can still use the partial data

## Acceptance Criteria

- [ ] `per_agent_timeout_seconds` increased to 480 (8 minutes)
- [ ] `max_total_time_seconds` increased to 900 (15 minutes)
- [ ] Timed-out agents preserve search count
- [ ] Timed-out agents preserve source list
- [ ] Timed-out agents generate readable partial report
- [ ] Synthesis can incorporate partial results

## Effort Estimate

- **Implementation**: 20 minutes
- **Testing**: 15 minutes
- **Total**: 35 minutes

## Rollback Plan

If longer timeouts cause issues:
1. Revert timeout values to previous (180/360)
2. Partial progress saving can remain (no downside)
