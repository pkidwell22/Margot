# BROWSER-010: Memory Architecture for Browser Agent

**Priority**: High  
**Branch**: `browser-skills`  
**Estimated Effort**: 4-6 hours  
**Dependencies**: Margot's existing memory system (procedural.py)

---

## Summary

The browser agent needs memory to learn from successful workflows. Currently, each task starts from scratch - the agent doesn't remember that "Enter key works better than clicking Search on LinkedIn" or that "Google Docs opens in a new tab from Drive."

This ticket integrates the browser agent with Margot's existing procedural memory system to store, retrieve, and learn from past executions.

---

## Problem Evidence

Without memory:
- Agent repeats mistakes it's made before
- Doesn't leverage site-specific knowledge across sessions
- Can't adapt based on what worked vs. what failed
- Every task decomposition starts from scratch

With memory (Margot's main agent):
- 26% accuracy improvement
- Learns user preferences and patterns
- Avoids known failure modes

---

## Architecture

### Integration with Existing Memory

Margot already has `ProceduralMemory` with:
- `create_workflow()` - Store workflow templates
- `retrieve()` - Hybrid search (tags + vector similarity)
- `record_usage()` - Track success/failure rates

Browser agent will use this system with browser-specific schemas.

### Memory Types for Browser Agent

#### 1. Workflow Memory (Procedural)
Stores successful task → step sequences:
```json
{
  "name": "linkedin_job_search",
  "description": "Search for jobs on LinkedIn",
  "workflow_template": {
    "steps": [
      {"action": "navigate", "target": "https://www.linkedin.com/jobs/"},
      {"action": "type", "target": "search_input", "selectors": ["textbox[placeholder*='Search']"]},
      {"action": "press_key", "key": "Enter", "note": "More reliable than clicking search button"}
    ],
    "success_indicators": ["URL contains 'keywords='", "Job cards visible"]
  },
  "tags": ["linkedin", "job_search", "navigation"],
  "success_rate": 0.95,
  "usage_count": 47
}
```

#### 2. Site Knowledge Memory
Stores site-specific quirks and patterns:
```json
{
  "name": "linkedin_site_knowledge",
  "description": "LinkedIn-specific browser automation knowledge",
  "workflow_template": {
    "domain": "linkedin.com",
    "quirks": [
      {"issue": "search_button_unreliable", "solution": "Use Enter key instead of clicking"},
      {"issue": "easy_apply_opens_modal", "solution": "Wait for modal before proceeding"},
      {"issue": "rate_limiting", "solution": "30-60s delay between applications"}
    ],
    "common_selectors": {
      "search_input": ["textbox[placeholder*='Search']", "input[aria-label*='Search']"],
      "job_cards": ["listitem[data-job-id]", ".job-card-container"],
      "easy_apply": ["button:has-text('Easy Apply')"]
    }
  },
  "tags": ["linkedin", "site_knowledge"]
}
```

#### 3. Failure Memory
Stores what NOT to do:
```json
{
  "name": "linkedin_failures",
  "description": "Known failure patterns on LinkedIn",
  "workflow_template": {
    "domain": "linkedin.com",
    "failures": [
      {
        "action": "click search button after typing",
        "failure_mode": "Click has no effect 60% of time",
        "solution": "Use Enter key instead"
      },
      {
        "action": "rapid job applications",
        "failure_mode": "Rate limited after 5-10 quick applications",
        "solution": "Add 30-60s delay between applications"
      }
    ]
  },
  "tags": ["linkedin", "failures", "anti_patterns"]
}
```

---

## Implementation

### Phase 1: Memory Retrieval Before Task Decomposition

**File**: `agent.py` - `_decompose_task()` method

Before decomposing a task, query procedural memory for relevant workflows:

```python
async def _decompose_task(self, task: str, skill_directory: str) -> list[dict]:
    """Break task into discrete steps, informed by memory."""
    
    # NEW: Query procedural memory for relevant workflows
    relevant_memories = await self._retrieve_relevant_memories(task)
    
    # Include memory context in decomposition prompt
    memory_context = self._format_memory_context(relevant_memories)
    
    prompt = get_task_decomposition_prompt(
        skill_directory=skill_directory,
        memory_context=memory_context  # NEW
    )
    # ... rest of decomposition
```

### Phase 2: Memory Storage After Task Completion

**File**: `agent.py` - `run()` method

After successful task completion, store the workflow:

```python
# At end of successful run():
if success:
    await self._store_successful_workflow(
        task=task,
        steps=completed_steps,
        skill_used=self.loaded_skill_content is not None
    )
```

After failed task, store the failure pattern:

```python
# At end of failed run():
if not success:
    await self._store_failure_pattern(
        task=task,
        failed_step=current_step_index,
        error=error_message,
        steps_before_failure=completed_steps
    )
```

### Phase 3: Memory-Informed Action Selection

**File**: `agent.py` - `_get_action_for_step()` method

When deciding actions, check for known good/bad patterns:

```python
async def _get_action_for_step(self, ...):
    # Query for site-specific knowledge
    current_domain = self._extract_domain(current_url)
    site_knowledge = await self._get_site_knowledge(current_domain)
    
    # Include in action selection prompt
    system_prompt = get_step_execution_prompt(
        skill_directory=skill_directory,
        loaded_skill_content=self.loaded_skill_content,
        site_knowledge=site_knowledge  # NEW
    )
```

---

## New Methods for BrowserAgent

```python
class BrowserAgent:
    def __init__(self, ...):
        # ... existing init
        self.procedural_memory = ProceduralMemory(user_id=None)  # Global workflows
    
    async def _retrieve_relevant_memories(
        self, 
        task: str,
        db: AsyncSession
    ) -> List[Dict]:
        """Retrieve relevant workflows for a task."""
        # Extract potential tags from task
        tags = self._extract_task_tags(task)
        
        # Query procedural memory
        workflows = await self.procedural_memory.retrieve(
            query=task,
            db=db,
            top_k=3,
            filters={"min_success_rate": 0.7}
        )
        
        return workflows
    
    def _extract_task_tags(self, task: str) -> List[str]:
        """Extract relevant tags from task description."""
        task_lower = task.lower()
        tags = []
        
        # Domain detection
        if "linkedin" in task_lower:
            tags.append("linkedin")
        if "google" in task_lower:
            tags.append("google")
        if "twitter" in task_lower or "x.com" in task_lower:
            tags.append("twitter")
        
        # Action detection
        if "search" in task_lower:
            tags.append("search")
        if "apply" in task_lower or "application" in task_lower:
            tags.append("job_application")
        if "post" in task_lower or "tweet" in task_lower:
            tags.append("posting")
        
        return tags
    
    async def _store_successful_workflow(
        self,
        task: str,
        steps: List[Dict],
        db: AsyncSession
    ) -> str:
        """Store a successful workflow for future reference."""
        tags = self._extract_task_tags(task)
        
        workflow_template = {
            "original_task": task,
            "steps": [
                {
                    "index": s["index"],
                    "description": s["description"],
                    "iterations": s.get("iterations", 1),
                    "forced": s.get("forced", False)
                }
                for s in steps
            ],
            "total_iterations": sum(s.get("iterations", 1) for s in steps),
            "forced_steps": sum(1 for s in steps if s.get("forced", False))
        }
        
        return await self.procedural_memory.create_workflow(
            db=db,
            name=f"browser_workflow_{tags[0] if tags else 'general'}",
            workflow_template=workflow_template,
            description=task,
            tags=tags + ["browser_workflow"]
        )
    
    async def _store_failure_pattern(
        self,
        task: str,
        failed_step: int,
        error: str,
        steps_before_failure: List[Dict],
        db: AsyncSession
    ) -> str:
        """Store a failure pattern to avoid in future."""
        tags = self._extract_task_tags(task) + ["failure", "anti_pattern"]
        
        workflow_template = {
            "original_task": task,
            "failure": {
                "step_index": failed_step,
                "error": error,
                "successful_steps": len(steps_before_failure)
            }
        }
        
        return await self.procedural_memory.create_workflow(
            db=db,
            name=f"browser_failure_{tags[0] if tags else 'general'}",
            workflow_template=workflow_template,
            description=f"FAILURE: {task} - {error}",
            tags=tags,
            metadata={"is_failure": True}
        )
    
    async def _get_site_knowledge(
        self,
        domain: str,
        db: AsyncSession
    ) -> Optional[Dict]:
        """Get site-specific knowledge from memory."""
        results = await self.procedural_memory.get_by_tags(
            db=db,
            tags=[domain, "site_knowledge"],
            limit=1
        )
        return results[0] if results else None
```

---

## Updated Prompts

### Task Decomposition Prompt Addition

```python
def get_task_decomposition_prompt(skill_directory: str, memory_context: str = "") -> str:
    prompt = f"""..existing prompt...

{f'''
## Learned Workflows (from memory)

The following workflows have been successful for similar tasks:

{memory_context}

Consider using these patterns, but adapt as needed for the current task.
''' if memory_context else ''}
"""
    return prompt
```

### Step Execution Prompt Addition

```python
def get_step_execution_prompt(..., site_knowledge: dict = None) -> str:
    prompt = f"""..existing prompt...

{f'''
## Site-Specific Knowledge

Known patterns for this site:
{json.dumps(site_knowledge.get('quirks', []), indent=2) if site_knowledge else 'None'}

Prefer these approaches based on past success.
''' if site_knowledge else ''}
"""
    return prompt
```

---

## Database Considerations

Uses existing `procedural_memories` table with pgvector. No schema changes needed.

Add indexes for browser-specific queries:

```sql
-- Index for browser workflow retrieval
CREATE INDEX idx_procedural_browser_workflows 
ON procedural_memories USING gin(tags) 
WHERE 'browser_workflow' = ANY(tags);
```

---

## Testing Plan

### Test 1: Memory Storage
```
1. Run LinkedIn job search task successfully
2. Verify workflow stored in procedural_memories
3. Check tags include ["linkedin", "job_search", "browser_workflow"]
```

### Test 2: Memory Retrieval
```
1. Run LinkedIn task successfully (stores workflow)
2. Run similar LinkedIn task
3. Verify memory context included in decomposition
4. Check if steps match stored workflow
```

### Test 3: Failure Learning
```
1. Run task that fails at step 5
2. Verify failure pattern stored
3. Run similar task
4. Verify failure pattern influences action selection
```

### Test 4: Site Knowledge
```
1. Pre-populate site knowledge for linkedin.com
2. Run LinkedIn task
3. Verify agent uses "Enter key" instead of "click search button"
```

---

## Success Criteria

1. ✅ Successful workflows stored in procedural memory
2. ✅ Failed workflows stored with failure context
3. ✅ Memory retrieved and included in task decomposition
4. ✅ Site-specific knowledge influences action selection
5. ✅ Success rate improves over repeated similar tasks
6. ✅ No regression on memory-free performance

---

## Future Enhancements

- **Automatic pattern extraction**: Analyze multiple successful workflows to extract common patterns
- **Confidence scoring**: Weight memory suggestions by success rate
- **Memory pruning**: Remove low-success-rate workflows automatically
- **Cross-user learning**: Share anonymized successful workflows across users
