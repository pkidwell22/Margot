# LOBSTER-06: Coordinator Skill Integration

**Feature**: Self-Extending Skills  
**Priority**: P1  
**Est. Time**: 3-4 hours  
**Dependencies**: LOBSTER-04, LOBSTER-05

---

## Architecture Review — Tool Assembly Path (February 16, 2026)

### Concrete Injection Points

**Tool registration:** `chat.py:initialize_tools_cache()` (line 627). Append `CREATE_SKILL_TOOL`, `LIST_SKILLS_TOOL`, and `DELETE_SKILL_TOOL` to the `tools` list. Also append all generated skills from `SkillRegistry.get_tool_definitions()`. All before `_TOOLS_CACHE = tools` at line 870.

**Tool dispatch:** `chat.py:execute_tool_call()` (line 1414). Add:
```python
elif function_name == "create_skill":
    return await _handle_create_skill(arguments)
elif function_name == "list_generated_skills":
    return await _handle_list_skills()
elif function_name == "delete_skill":
    return await _handle_delete_skill(arguments)
elif function_name.startswith("skill_"):
    # Already handled by LOBSTER-05
```

**Prompt template:** `coordinator.txt` does NOT currently contain a `{generated_skills_summary}` placeholder — there are zero references to `generated_skills` anywhere in the prompt. This ticket must ADD a new section to the prompt (not "populate an existing placeholder"). Check how `coordinator.txt` is currently loaded in the message construction (chat.py lines 4136-4387). If it's a raw `Path.read_text()`, add a `.replace()` call after loading to support the new placeholder. Also check `app/services/coordinator_prompts.py` — if that service already does prompt interpolation, add the placeholder handling there instead of in chat.py.

### Critical Guards

**Infinite loop prevention:** Generated skills CANNOT invoke coordinator tools. The skill executor runs in a sandboxed import context — it should never import from `app.routers.chat` or `app.services`. The validator in LOBSTER-04 now includes explicit bans for `from app` and `import app` in BANNED_PATTERNS. **Verify these bans are present** when implementing LOBSTER-06 — if LOBSTER-04 was modified after writing, confirm the patterns exist in `skill_validator.py`.

**Namespace collision:** Validate generated skill names against the existing tool registry:
```python
# In SkillGenerator.create_skill(), after LLM generates the name:
existing_names = {t["function"]["name"] for t in _TOOLS_CACHE}
candidate = f"skill_{skill_name}"
if candidate in existing_names or skill_name in existing_names:
    return {"success": False, "error": f"Name '{skill_name}' conflicts with existing tool '{candidate}'"}
```

**Maximum skill count:** Set a hard limit of 20 generated skills. Beyond that, the coordinator prompt bloats significantly (each skill adds ~100 tokens to the tool list):
```python
MAX_GENERATED_SKILLS = 20

# In SkillGenerator.create_skill():
current_count = len(self.get_all_skills())
if current_count >= MAX_GENERATED_SKILLS:
    return {"success": False, "error": f"Maximum {MAX_GENERATED_SKILLS} generated skills reached. Delete unused skills first."}
```

### Missing Tools (Must Add)

The original ticket only had `create_skill` and a mention of `list_generated_skills`. Add these as full coordinator tools:

**`list_generated_skills`** — Essential for the user and coordinator to know what skills exist.

**`delete_skill`** — Without this, the only way to remove a skill is the admin API. The user should be able to say "delete the check_ssl skill."

```python
DELETE_SKILL_TOOL = {
    "type": "function",
    "function": {
        "name": "delete_skill",
        "description": "Delete a generated skill permanently. Use when the user asks to remove a custom tool/skill.",
        "parameters": {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "Name of the skill to delete (without the skill_ prefix)"
                }
            },
            "required": ["skill_name"]
        }
    }
}
```

### Hot-Registration After create_skill

After `create_skill` succeeds within a ReAct loop iteration, the new skill needs to be callable in subsequent iterations of the **same conversation**. Since `get_tools_for_query()` returns `_TOOLS_CACHE` as-is, and `_TOOLS_CACHE` is a global mutable list:

```python
# After successful skill creation:
if result["success"]:
    new_tool_def = SkillRegistry.get_tool_definitions()[-1]  # Most recently added
    _TOOLS_CACHE.append(new_tool_def)  # Mutate the global
    logger.info(f"[COORDINATOR] Hot-registered: {new_tool_def['function']['name']}")
```

This is safe because `_TOOLS_CACHE` is a plain Python list and the append happens within the same asyncio event loop (no threading concerns).

---

## Problem

LOBSTER-04 creates skills and LOBSTER-05 can execute them, but the coordinator doesn't know they exist. We need to wire everything together: add `create_skill` as a coordinator tool, inject generated skill tools into the coordinator's tool set, and route `skill_*` tool calls to the executor.

## Goal

- Coordinator has a `create_skill` tool it can invoke when it hits a capability gap
- All generated skills appear as `skill_<n>` tools in the coordinator's tool set
- The coordinator prompt includes a summary of available generated skills
- End-to-end flow works: user asks for something → coordinator creates skill → skill is immediately usable

## Implementation

### Step 1: Add `create_skill` Tool Definition

This is a coordinator tool that triggers the SkillGenerator pipeline.

Find where coordinator tools are registered in `chat.py` → `initialize_tools_cache()` (line ~627) and add:

```python
CREATE_SKILL_TOOL = {
    "type": "function",
    "function": {
        "name": "create_skill",
        "description": "Create a new reusable tool/skill when no existing tool can handle a task. The skill will be auto-generated, tested, and made immediately available. Use this when a task would benefit from a reusable function — not for one-off commands (use shell for those).",
        "parameters": {
            "type": "object",
            "properties": {
                "description": {
                    "type": "string",
                    "description": "Clear description of what the skill should do. Include expected inputs, outputs, and any specific requirements. Example: 'Check the SSL certificate expiry date for a given domain and return days until expiry, issuer, and subject.'"
                }
            },
            "required": ["description"]
        }
    }
}
```

### Step 2: Inject Generated Skills into Tool Assembly

**File**: `margot-backend/app/routers/chat.py` → `initialize_tools_cache()` (line ~627)

Find where the coordinator's tool list is assembled and add generated skills:

```python
from app.services.skill_registry import SkillRegistry

async def _assemble_tools(self, ...):
    tools = []
    
    # ... existing tool assembly ...
    # ... browser lite tools (LOBSTER-02) ...
    
    # Skill creation + generated skills (gated by feature flag from LOBSTER-04)
    if settings.enable_generated_skills:
        tools.append(CREATE_SKILL_TOOL)
        tools.append(LIST_SKILLS_TOOL)
        tools.append(DELETE_SKILL_TOOL)
        
        # Generated skills (loaded from registry)
        generated_tools = SkillRegistry.get_tool_definitions()
        tools.extend(generated_tools)
    
    return tools
```

### Step 3: Route Tool Calls

**File**: `margot-backend/app/routers/chat.py` → `execute_tool_call()` (line ~1414)

In the tool dispatch handler, add routing for `create_skill` and `skill_*` tools:

```python
from app.services.skill_generator import SkillGenerator
from app.services.skill_executor import SkillExecutor

async def _execute_tool(self, tool_name: str, arguments: dict) -> str:
    # Skill creation
    if tool_name == "create_skill":
        generator = SkillGenerator()
        result = await generator.create_skill(
            description=arguments["description"]
        )
        
        if result["success"]:
            # IMPORTANT: The new skill is now available for subsequent iterations
            # of this ReAct loop. The tool list should be refreshed.
            # If your tool list is assembled once per conversation, you may need
            # to dynamically add the new tool to the current iteration's list.
            logger.info(f"[COORDINATOR] New skill created: skill_{result['skill_name']}")
        
        return json.dumps(result)
    
    # Generated skill execution
    if tool_name.startswith("skill_"):
        skill_name = tool_name[6:]  # Remove "skill_" prefix
        return await SkillExecutor.run(skill_name, arguments)
    
    # ... existing tool routing ...
```

### Step 4: Dynamic Tool List Refresh

After `create_skill` succeeds, the new tool needs to be available in subsequent ReAct iterations of the *same conversation*. There are two approaches:

**Option A (Simple):** Re-assemble the full tool list at the start of each ReAct iteration. This is slightly wasteful but guarantees new skills are always visible.

**Option B (Efficient):** After `create_skill` succeeds, dynamically append the new tool definition to the current iteration's tool list. This requires access to the mutable tool list within the ReAct loop.

Choose whichever matches your existing ReAct loop structure. If tools are assembled once at conversation start, go with Option A.

### Step 5: Update Coordinator Prompt

**File**: `margot-backend/prompts/coordinator.txt`

Add a skill creation section (this can go after the tiered tool selection from LOBSTER-01):

```
## Creating New Skills

You have the ability to create new reusable tools using `create_skill`. This is one of
your most powerful capabilities — it means you can extend yourself.

USE create_skill WHEN:
- A task would benefit from a reusable function (not a one-off command)
- You find yourself wishing a specific tool existed
- The task involves data transformation, API calls, or complex logic that
  can't be done with a simple shell command
- The user asks you to "learn how to" or "remember how to" do something technical

DO NOT USE create_skill WHEN:
- An existing tool already handles the task (check your tool list first!)
- A simple shell command would suffice (Tier 2 from tool selection)
- The task is truly one-off and won't recur
- The task requires access to Margot's internal systems (MCP clients, database, etc.)
  Generated skills are sandboxed and can only use approved Python libraries.

AFTER create_skill SUCCEEDS:
- The new skill is immediately available as a tool named "skill_<n>"
- You can use it in this conversation and all future conversations
- Tell the user what you created and that it's now a permanent capability

CURRENTLY AVAILABLE GENERATED SKILLS:
{generated_skills_summary}
```

Since this placeholder doesn't exist yet in `coordinator.txt`, **add** the entire "Creating New Skills" section above to the prompt file, including the `{generated_skills_summary}` line. Then populate it at prompt assembly time:

```python
# When building the coordinator prompt
from app.services.skill_registry import SkillRegistry

def _build_system_prompt(self):
    template = load_prompt("coordinator.txt")
    
    # Replace skill summary placeholder
    skills_summary = SkillRegistry.get_skill_summary()
    prompt = template.replace("{generated_skills_summary}", skills_summary)
    
    return prompt
```

### Step 6: Add Skill List Tool (Optional but Useful)

Add a lightweight tool that lists available generated skills:

```python
LIST_SKILLS_TOOL = {
    "type": "function",
    "function": {
        "name": "list_generated_skills",
        "description": "List all generated skills with their descriptions and usage stats. Use when the user asks what custom skills/tools are available.",
        "parameters": {
            "type": "object",
            "properties": {}
        }
    }
}

# In execution handler:
if tool_name == "list_generated_skills":
    from app.services.skill_generator import SkillGenerator
    generator = SkillGenerator()
    skills = generator.get_all_skills()
    if not skills:
        return json.dumps({"message": "No generated skills yet. I can create new ones with create_skill."})
    return json.dumps(skills, default=str)
```

## Files Modified

- `margot-backend/app/routers/chat.py` — Tool registration in `initialize_tools_cache()` (~line 860), execution routing in `execute_tool_call()` (~line 1414), display names in `TOOL_DISPLAY_NAMES` (line 386), prompt interpolation for skills summary
- `margot-backend/prompts/coordinator.txt` — ADD new "Creating New Skills" section + `{generated_skills_summary}` placeholder (this section does not exist yet in the prompt)
- `margot-backend/app/services/skill_validator.py` — Verify `from app` / `import app` bans exist (added in LOBSTER-04)

## Testing

### End-to-End Flow

1. **Ask Margot**: "Create a tool that checks if a website is up and returns the response time"
   - Expected: Coordinator calls `create_skill` with description
   - Skill generator creates code, validates, tests, persists
   - Returns success message to coordinator
   - Coordinator tells user: "I've created a new skill called 'check_website_uptime' that..."

2. **In the same conversation, ask**: "Is mountainmeadowsystems.com up?"
   - Expected: Coordinator uses `skill_check_website_uptime` (the just-created tool)
   - Returns response time and status

3. **Start a new conversation, ask**: "Check if google.com is responding"
   - Expected: Coordinator has `skill_check_website_uptime` from registry (persisted)
   - Uses it without needing to create it again

4. **Ask**: "What custom skills do you have?"
   - Expected: Uses `list_generated_skills` or reads from prompt context

5. **Ask**: "Check my GA4 traffic" (existing tool)
   - Expected: Uses Google Cloud tools, NOT create_skill (Tier 1 wins)

### Edge Cases

- Ask to create a skill that already exists → Should version it (v2)
- Ask to create a skill with dangerous imports → Should fail validation with clear error
- Create skill + use skill within the same ReAct loop → New skill must be available

## Rollback

Remove `create_skill` and `skill_*` routing from the coordinator. Remove generated skills from tool assembly. Prompt reverts to not mentioning skill creation.

## Success Criteria

- [ ] `create_skill` appears in coordinator's tool list
- [ ] `list_generated_skills` appears in coordinator's tool list
- [ ] `delete_skill` appears in coordinator's tool list
- [ ] Generated skills appear as `skill_*` tools in the coordinator's tool list
- [ ] Coordinator creates and uses a skill in a single conversation (hot-registration works)
- [ ] Skills persist across server restarts
- [ ] Coordinator prefers existing tools over creating new skills
- [ ] Prompt includes current generated skills summary
- [ ] User can ask what skills are available
- [ ] User can delete skills via natural language
- [ ] Generated skills cannot call coordinator tools (infinite loop prevention)
- [ ] Skill names are validated against existing tool registry (no collisions)
- [ ] Maximum 20 generated skills enforced
