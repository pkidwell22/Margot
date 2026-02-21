# LOBSTER3-002: Procedural + Episodic Memory Pre-Check (CONSULT)

Time estimate (aggressive): 3-4 hours

## Problem Statement

The procedural memory layer is fully implemented — workflow templates, JSONB storage, tag-based retrieval, semantic search with success-rate weighting, usage tracking. But nothing reads it at decision time. The coordinator enters every task blind, as if it has never seen a similar request before, even when a successful workflow for that exact type of task is sitting in the database.

This is the retrieval side of the learning loop. Without it, even perfect failure diagnosis and procedural memory storage (tickets 003-005) produce memories that are never used.

## Scope

- Before the first ReAct iteration, query procedural AND episodic memory with the user's intent.
- If relevant workflows exist with sufficient confidence, inject them into the coordinator's context.
- If relevant past conversations exist, inject episodic summaries alongside procedures.
- The coordinator prompt gets a new section instructing it to consult injected procedures and episodic context before improvising.
- Total token budget: ~250-500 tokens (3 workflows + 2 episodes max).

## Non-Goals

- No changes to procedural or episodic memory storage or APIs (already working).
- No automatic workflow execution — the coordinator still decides what to do, procedures are advisory.
- No episodic memory write-back — this ticket only reads, doesn't modify episodic memories.

## Dependencies

- Upstream: None. Can run in parallel with LOBSTER3-001.
- Downstream: LOBSTER3-003 (outcome feedback makes pre-check more valuable over time), LOBSTER3-007.

## Technical Design

### Injection Point

The memory injection already happens at chat.py:3024 via `inject_memory_context()` (called around chat.py:4567). The `memory_manager.get_context()` method already queries all four memory layers including procedural. However, looking at the actual code path:

1. `get_context()` calls `procedural.retrieve()` with the user query.
2. Results are formatted by `format_context_for_llm()` into a markdown section.
3. This gets inserted as `messages[1]` content.

**The infrastructure already exists.** The issue is twofold:

a) The coordinator prompt (`prompts/coordinator.txt`) has NO instruction to pay attention to procedural memory when it's injected. It doesn't know what to do with a "Known Procedures" section in its context.

b) The procedural memory retrieval threshold may be too strict or too loose — it hasn't been tuned because nobody's been reading the output.

### Changes Required

#### 1. Coordinator Prompt Addition

Add a new section to `prompts/coordinator.txt` after the tiered tool selection strategy:

```
## Procedural Memory

If a "Relevant Procedures" section appears in your context, it means this task is similar 
to something done before. Consider using the suggested workflow as a starting point, but 
adapt as needed. If the procedure has a low success rate, be extra careful to verify each 
step's output before proceeding.

If a "Related Past Conversations" section appears, use it to resolve ambiguous references 
like "the same report" or "that client" — the episodic context tells you specifically what 
was done before.

You are NOT required to follow stored procedures — they are suggestions based on past 
experience, not mandates.
```

#### 2. Enhanced Procedural Context Formatting

The existing `format_context_for_llm()` in `memory_manager.py` formats procedural memories, but likely as a simple text dump. Enhance it to be actionable:

```python
def format_procedural_context(workflows: list[dict]) -> str:
    """Format procedural memories as actionable playbooks for the coordinator."""
    if not workflows:
        return ""
    
    sections = ["## Known Procedures\n"]
    for wf in workflows:
        success_pct = int(wf.get("success_rate", 0) * 100)
        confidence = "HIGH" if wf["success_rate"] >= 0.7 else "LOW"
        sections.append(f"### {wf['name']} (success: {success_pct}%, confidence: {confidence})")
        sections.append(f"_{wf.get('description', 'No description')}_")
        sections.append(f"Used {wf.get('usage_count', 0)} times. Tags: {', '.join(wf.get('tags', []))}")
        
        # Format the workflow template as a step sequence
        template = wf.get("workflow_template", {})
        steps = template.get("steps", [])
        if steps:
            sections.append("\n**Steps:**")
            for i, step in enumerate(steps, 1):
                tool = step.get("tool", step.get("action", "unknown"))
                desc = step.get("description", "")
                sections.append(f"{i}. `{tool}` — {desc}" if desc else f"{i}. `{tool}`")
        
        sections.append("")  # blank line between procedures
    
    return "\n".join(sections)
```

#### 3. Retrieval Tuning

Adjust procedural memory retrieval parameters for the pre-check context:

```python
# In memory_manager.get_context() or the procedural retrieval call
# Actual method: procedural.retrieve() (retrieve_by_query exists as a thin alias,
# but retrieve() is the canonical API and supports filters).
# Accepts filters dict for min_success_rate.
procedural_results = await self.procedural.retrieve(
    query=user_query,
    db=db,
    top_k=3,              # At most 3 relevant procedures
    filters={
        "min_success_rate": 0.3,  # Include even low-success procedures as cautionary context
    },
)

# retrieve() does not accept a direct min_similarity arg.
# Enforce similarity threshold in caller before formatting.
procedural_results = [
    p for p in procedural_results
    if p.get("similarity", 0.0) >= 0.5
][:3]
```

The weighted scoring (`similarity * success_rate`) naturally ranks reliable procedures higher.

#### 4. Episodic Memory Retrieval

Alongside procedural retrieval, query episodic memory for relevant past conversations:

```python
# In memory_manager.get_context() alongside procedural retrieval
episodic_results = await self.episodic.retrieve(
    query=user_query,
    db=db,
    top_k=2,              # Max 2 episodes
    min_importance=0.5,   # Only meaningful conversations
)

def format_episodic_context(episodes: list[dict]) -> str:
    """Format past conversation summaries. Max 200 tokens budget."""
    if not episodes:
        return ""
    lines = ["## Related Past Conversations\n"]
    for ep in episodes[:2]:
        days_ago = (datetime.utcnow() - ep["created_at"]).days
        time_label = f"{days_ago}d ago" if days_ago > 0 else "today"
        lines.append(f"- **{time_label}**: {ep['summary'][:150]}")
        if ep.get("key_topics"):
            lines.append(f"  Topics: {', '.join(ep['key_topics'][:4])}")
    return "\n".join(lines)
```

## Files/Modules Likely Touched

- `margot-backend/prompts/coordinator.txt` — Add procedural + episodic memory instruction section
- `margot-backend/app/services/memory/memory_manager.py` — Enhanced procedural + episodic context formatting
- `margot-backend/app/services/memory/procedural.py` — Verify/tune retrieval parameters
- `margot-backend/app/services/memory/episodic.py` — Verify retrieval API compatibility
- `margot-backend/tests/test_procedural_precheck.py` — New tests

## Acceptance Criteria (Pass/Fail)

- **Pass**: When procedural memory contains a workflow matching the user's query, it appears in the coordinator's context as a formatted playbook with success rate.
- **Pass**: The coordinator prompt instructs the model to consult procedures before improvising.
- **Pass**: Procedures with success_rate >= 0.7 are labeled HIGH confidence; below 0.7 labeled LOW.
- **Pass**: At most 3 procedures and 2 episodic summaries are injected (no context bloat).
- **Pass**: Episodic context resolves ambiguous references ("the same report") by surfacing specific past conversations.
- **Pass**: Total injected context stays within ~250-500 tokens.
- **Pass**: When no procedures or episodes match, the coordinator context is unchanged from current behavior.
- **Fail**: Memory injection adds >50ms to the pre-LLM-call path.
- **Fail**: Irrelevant procedures (similarity < 0.5) are injected and confuse the coordinator.

## Rollback

Remove the prompt section from `coordinator.txt` and revert formatting changes. Procedural memory retrieval was already running (just unused), so no data loss.
