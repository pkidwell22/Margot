# Margot 10x Implementation Plan — Week of 2026-02-16

Three features to reach parity (or better) with OpenClaw's core differentiators. Ordered by dependency — Feature 3 should be implemented first as it unblocks the others.

---

## Feature 3: Unrestricted Computer Use as Default Paradigm

**Priority**: Implement FIRST — this is the foundation the other features build on.

**Goal**: Promote shell execution and browser automation from "specialized modes" to always-available fallbacks within the coordinator's ReAct loop, so Grok can attempt *any* task even without a purpose-built tool.

### Current State

- Desktop Commander provides 21 tools (file read/write/search, directory listing, terminal processes) but is positioned as one tool category among many in the coordinator's decision tree.
- Browser Agent requires the user to toggle "Browser Control" mode via a globe icon in ChatInput.tsx. Without this toggle, the coordinator has no browser capability.
- The coordinator prompt (`prompts/coordinator.txt`) has a hardcoded decision tree that routes to specific tool categories. If no category matches, Grok answers from knowledge — it never tries shell commands or browser actions as a fallback.

### Target State

- The coordinator can always execute arbitrary shell commands via Desktop Commander without any toggle.
- The coordinator can invoke lightweight browser actions (navigate, read page, fill form) without requiring the Browser Control toggle. The toggle remains for *heavy* multi-step orchestration (LinkedIn apply flows, etc.).
- The coordinator prompt explicitly instructs Grok: "If no specific tool exists for a task, try accomplishing it via shell commands or browser navigation before giving up."
- Safety guardrails prevent destructive operations (rm -rf, sudo, etc.) without explicit user confirmation.

### Implementation

#### 3A. Promote Shell to Universal Fallback

**Files to modify**:
- `margot-backend/prompts/coordinator.txt`
- `margot-backend/app/routers/chat.py` → `initialize_tools_cache()` + `execute_tool_call()` for tool registration and dispatch

**Changes to coordinator prompt** — Replace the current rigid decision tree with a tiered approach:

```
TOOL SELECTION STRATEGY (in priority order):

1. SPECIFIC TOOL: If a purpose-built tool exists for the task (Gmail, GA4, GitHub, etc.), use it.
   These are always more reliable and efficient than shell/browser for their specific domain.

2. DESKTOP COMMANDER: If the task involves files, processes, or system operations on the Mac,
   use Desktop Commander tools (read_file, write_file, search_files, execute_command, etc.).

3. SHELL EXECUTION: If no specific tool exists but the task could be accomplished with a
   terminal command (installing packages, running scripts, processing data, API calls with curl,
   checking system status), use Desktop Commander's execute_command / start_process.
   
   Examples of good shell fallback use:
   - "What's my disk usage?" → execute_command("df -h")
   - "Convert this CSV to JSON" → execute_command("python3 -c '...'")
   - "What processes are using the most memory?" → execute_command("ps aux --sort=-%mem | head -20")
   - "Ping google.com" → execute_command("ping -c 4 google.com")
   - "What's my IP address?" → execute_command("curl -s ifconfig.me")

4. BROWSER NAVIGATION: If the task requires interacting with a website and no API tool exists,
   use browser tools to navigate, read, and interact with web pages.
   
   Examples of good browser fallback use:
   - "Check the status page for Vercel" → browser_navigate + browser_snapshot
   - "What's on the homepage of X website?" → browser_navigate + browser_snapshot
   - "Fill out this form on [site]" → browser tools

5. DIRECT ANSWER: Only if none of the above approaches would work, answer from knowledge.

NEVER say "I can't do that" without first considering whether shell commands or browser
navigation could accomplish the task.
```

**Safety layer** — Add to coordinator prompt:

```
SHELL SAFETY RULES:
- NEVER run destructive commands without user confirmation: rm -rf, sudo, format, mkfs,
  dd, chmod -R, chown -R, or anything that modifies system files.
- NEVER expose secrets, passwords, or API keys in command output to the user.
- For long-running processes, use start_process instead of execute_command to avoid timeouts.
- If a command fails, report the error and suggest alternatives — don't retry blindly.
- Cap command output at reasonable length; summarize if verbose.
```

#### 3B. Lightweight Browser Access Without Toggle

**Current routing** (in `app/mcp/tools/browser_control.py` or chat router):
The browser agent is only invoked when `use_browser_control=True` (from the toggle) or `[BROWSER CONTROL MODE]` prefix. This means the coordinator literally cannot browse a website during normal conversation.

**Proposed architecture**: Split browser capability into two tiers:

| Tier | Trigger | Capabilities | Uses |
|------|---------|-------------|------|
| **Lite** (always available) | Coordinator selects browser tools in ReAct loop | `browser_navigate`, `browser_snapshot`, `browser_click`, `browser_type`, `browser_wait_for` | Reading pages, checking status, simple interactions |
| **Full** (toggle required) | User enables Browser Control toggle | Full BrowserOrchestrator + RalphLoop | Multi-step workflows, LinkedIn apply, complex automation |

**Implementation approach**:

1. **Register browser lite tools with the coordinator's tool set** — Currently, the coordinator's available tools are assembled from MCP clients (Desktop Commander, GitHub, Google Cloud) plus custom tools (web search, etc.). Browser tools are NOT in this list unless the toggle is on.

   **File**: `margot-backend/app/routers/chat.py` → `initialize_tools_cache()` (line ~627)
   
   Add a subset of browser tools to the coordinator's always-available tool list:
   ```python
   BROWSER_LITE_TOOLS = [
       "browser_navigate",
       "browser_snapshot", 
       "browser_click",
       "browser_type",
       "browser_press_key",
       "browser_wait_for",
   ]
   ```
   
   These should be registered as coordinator tools that route to the Playwright MCP client, gated only by whether Chrome CDP is actually running (not by a user toggle).

2. **Chrome connection check** — Before executing browser lite tools, check if Chrome is connected:
   
   **File**: `margot-backend/app/services/browser_control/connection.py` (already exists)
   
   If Chrome is not connected, the tool should return a helpful error:
   ```
   "Chrome is not connected. To enable browser capabilities, launch Chrome with:
   margot-chrome (or /Applications/Google Chrome.app/... --remote-debugging-port=9222)"
   ```
   
   The coordinator should then fall back to web_search or direct answer.

3. **Keep the toggle for full orchestration** — The Browser Control toggle now means "enable multi-step Ralph Loop orchestration" rather than "enable any browser access at all."

   **File**: `margot-ui/src/components/ChatInput.tsx` — Update tooltip:
   ```
   Old: "Browser Control"
   New: "Browser Automation" (or "Full Browser Control")
   ```

#### 3C. Update Tool Documentation in Coordinator Prompt

**File**: `margot-backend/prompts/coordinator.txt`

Add a section describing the browser lite tools and when to use them vs. web_search:

```
BROWSER LITE TOOLS (always available when Chrome is connected):
- browser_navigate: Go to any URL
- browser_snapshot: Get page content as accessibility tree
- browser_click: Click elements by reference ID
- browser_type: Type text into fields
- browser_press_key: Press keyboard keys
- browser_wait_for: Wait for elements to appear

Use browser tools INSTEAD of web_search when:
- You need to interact with a page (click, fill forms, navigate)
- You need the full rendered content of a specific URL (not just search snippets)
- The user asks about a specific website's current state

Use web_search INSTEAD of browser when:
- You need to find/discover information across multiple sources
- You don't know the specific URL yet
- Simple factual lookup
```

### Testing

1. Ask Margot "What's my disk usage?" → Should use execute_command("df -h") without being told to.
2. Ask "Check if vercel.com/status shows any incidents" → Should navigate browser (if Chrome connected) or fall back gracefully.
3. Ask "Convert this text to uppercase: hello world" → Should use shell `echo "hello world" | tr '[:lower:]' '[:upper:]'` or answer directly (either is fine).
4. Ask "Install the python package requests" → Should use execute_command("pip3 install requests") with a confirmation step.
5. Verify that destructive commands get a safety prompt before execution.

### Rollback

If shell fallback causes issues (e.g., Grok over-uses shell for things that have specific tools), tighten the coordinator prompt priority instructions. The specific tools should always win when they exist.

---

## Feature 1: Self-Extending Skills / Autonomous Tool Generation

**Priority**: Implement SECOND — depends on Feature 3's shell execution fallback being stable.

**Goal**: When Margot encounters a task she can't handle with existing tools, she can autonomously write a Python function, test it in a sandbox, and register it as a reusable callable tool — creating a self-improving feedback loop.

### Current State

- Skills V2 framework exists but skills are **static markdown files** with context/instructions, not executable code. They inform the LLM about how to approach a task but don't add new callable tools.
- Skill frontmatter defines triggers, domains, agent types, but `allowed_tools` refers to existing tools — skills can't create new ones.
- Skills API exists (`app/routers/skills.py`) with CRUD endpoints (POST /skills, PUT, DELETE, GET).
- Freya (coding subagent) can generate code but is isolated behind a toggle and has no connection to tool registration.
- Desktop Commander can write files and execute commands.
- Skill scaffolding script exists: `python scripts/init_skill.py`.

### Target State

- A new coordinator tool called `create_skill` that Grok can invoke when it hits a capability gap.
- The skill creation pipeline: Grok writes a Python function → saves it to a skill directory → runs a test → if tests pass, hot-registers the function as a new callable tool → persists across restarts.
- A `generated_skills/` directory for auto-created skills, separate from manually authored ones.
- Skills have a standardized interface so the coordinator can call them like any other tool.
- A skill registry that loads generated skills on startup and supports runtime registration.
- Skills survive server restarts (persisted to disk) and can be viewed/managed/deleted by the user.

### Architecture

#### Skill as Executable Python Function

Each generated skill is a self-contained Python file with a standard interface:

```
margot-backend/
├── generated_skills/
│   ├── registry.json              # Manifest of all generated skills
│   ├── convert_csv_to_json/
│   │   ├── skill.py               # The executable function
│   │   ├── skill_meta.json        # Tool schema (name, description, parameters)
│   │   ├── test_skill.py          # Auto-generated test
│   │   └── SKILL.md               # Skills V2 compatible frontmatter
│   ├── check_ssl_certificate/
│   │   ├── skill.py
│   │   ├── skill_meta.json
│   │   ├── test_skill.py
│   │   └── SKILL.md
```

**skill.py** template:
```python
"""
Auto-generated skill: convert_csv_to_json
Created: 2026-02-16T14:30:00Z
Description: Converts a CSV file to JSON format
"""
import json
import csv
from pathlib import Path

async def execute(file_path: str, output_path: str = None) -> dict:
    """
    Convert a CSV file to JSON.
    
    Args:
        file_path: Path to the CSV file
        output_path: Optional output path. Defaults to same name with .json extension.
    
    Returns:
        dict with 'success', 'output_path', 'row_count', and 'preview' keys
    """
    try:
        path = Path(file_path)
        if not path.exists():
            return {"success": False, "error": f"File not found: {file_path}"}
        
        with open(path, 'r') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
        
        out = Path(output_path) if output_path else path.with_suffix('.json')
        with open(out, 'w') as f:
            json.dump(rows, f, indent=2)
        
        return {
            "success": True,
            "output_path": str(out),
            "row_count": len(rows),
            "preview": rows[:3] if rows else []
        }
    except Exception as e:
        return {"success": False, "error": str(e)}
```

**skill_meta.json** template:
```json
{
    "name": "convert_csv_to_json",
    "description": "Converts a CSV file to JSON format. Reads CSV with headers and outputs a JSON array of objects.",
    "parameters": {
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "Path to the CSV file to convert"
            },
            "output_path": {
                "type": "string",
                "description": "Optional output path. Defaults to same name with .json extension."
            }
        },
        "required": ["file_path"]
    },
    "created_at": "2026-02-16T14:30:00Z",
    "created_by": "auto",
    "version": 1,
    "tags": ["file-conversion", "csv", "json"],
    "test_status": "passed",
    "usage_count": 0,
    "last_used": null
}
```

#### The `create_skill` Coordinator Tool

**New file**: `margot-backend/app/services/skill_generator.py`

This is the core pipeline. The coordinator calls `create_skill` with a description of what the skill should do. The pipeline:

1. **Generate** — Grok (or a cheaper model like GPT-4o-mini for code gen) writes the `skill.py`, `skill_meta.json`, and `test_skill.py`.
2. **Sandbox test** — Execute `test_skill.py` in a subprocess with timeout (30s), restricted permissions, and captured output.
3. **Validate** — Check that:
   - The function has the correct `async def execute(**kwargs) -> dict` signature.
   - The meta.json has valid tool schema.
   - Tests passed.
   - No dangerous imports (os.system, subprocess with shell=True, eval, exec, __import__).
4. **Register** — Add the tool to the coordinator's available tool set at runtime.
5. **Persist** — Write files to `generated_skills/` directory and update `registry.json`.

```python
class SkillGenerator:
    """Generates, tests, and registers new tools from natural language descriptions."""
    
    GENERATED_SKILLS_DIR = Path("generated_skills")
    REGISTRY_FILE = GENERATED_SKILLS_DIR / "registry.json"
    
    # Imports that are NEVER allowed in generated skills
    BANNED_IMPORTS = [
        "os.system", "subprocess", "eval", "exec", "__import__",
        "shutil.rmtree", "pathlib.Path.unlink",  # destructive file ops
    ]
    
    # Imports that are allowed (whitelist approach is safer)
    ALLOWED_STDLIB = [
        "json", "csv", "re", "datetime", "math", "statistics",
        "pathlib", "collections", "itertools", "functools",
        "urllib.parse", "base64", "hashlib", "textwrap",
        "html", "xml.etree.ElementTree",
    ]
    
    ALLOWED_THIRDPARTY = [
        "httpx", "aiohttp",  # HTTP requests (async)
        "beautifulsoup4", "bs4",  # HTML parsing  
        "pydantic",  # Data validation
        "PIL", "Pillow",  # Image processing
    ]
    
    async def create_skill(
        self,
        description: str,
        test_cases: list[str] = None,
        model: str = "openai/gpt-4o-mini"  # Cheap model for code gen
    ) -> dict:
        """
        Full pipeline: generate → test → validate → register → persist.
        
        Args:
            description: Natural language description of what the skill should do
            test_cases: Optional specific test scenarios
            model: Model to use for code generation
            
        Returns:
            dict with success status, skill name, and details
        """
        # Step 1: Generate code via LLM
        skill_name, code, meta, tests = await self._generate_code(description, model)
        
        # Step 2: Write to temp directory first
        temp_dir = self.GENERATED_SKILLS_DIR / f".tmp_{skill_name}"
        await self._write_skill_files(temp_dir, code, meta, tests)
        
        # Step 3: Validate (static analysis)
        validation = await self._validate_skill(temp_dir / "skill.py")
        if not validation["valid"]:
            shutil.rmtree(temp_dir)
            return {"success": False, "error": f"Validation failed: {validation['errors']}"}
        
        # Step 4: Run tests in sandbox
        test_result = await self._run_tests(temp_dir)
        if not test_result["passed"]:
            shutil.rmtree(temp_dir)
            return {"success": False, "error": f"Tests failed: {test_result['output']}"}
        
        # Step 5: Move to permanent location
        final_dir = self.GENERATED_SKILLS_DIR / skill_name
        if final_dir.exists():
            # Skill already exists — increment version
            meta["version"] = self._get_next_version(skill_name)
        temp_dir.rename(final_dir)
        
        # Step 6: Hot-register with coordinator
        await self._register_tool(skill_name, final_dir)
        
        # Step 7: Update registry
        await self._update_registry(skill_name, meta)
        
        return {
            "success": True,
            "skill_name": skill_name,
            "description": meta["description"],
            "parameters": meta["parameters"],
            "test_status": "passed",
            "message": f"Skill '{skill_name}' created and registered. It's now available as a tool."
        }
    
    async def _generate_code(self, description: str, model: str):
        """Use LLM to generate skill code, metadata, and tests."""
        prompt = f"""Generate a Python skill for the following task:

{description}

You must produce exactly 3 outputs:

1. skill.py — An async Python function with this exact signature:
   async def execute(**kwargs) -> dict
   - Must return a dict with at least a "success" key (bool)
   - Must handle all errors internally (never raise exceptions to caller)
   - Must include docstring with Args and Returns
   - Only use these stdlib imports: {', '.join(self.ALLOWED_STDLIB)}
   - Only use these third-party imports: {', '.join(self.ALLOWED_THIRDPARTY)}
   - NEVER use: os.system, subprocess, eval, exec, __import__

2. skill_meta.json — Tool schema with:
   - name: snake_case, descriptive (e.g., "convert_csv_to_json")
   - description: One clear sentence
   - parameters: JSON Schema object with properties and required fields

3. test_skill.py — At least 2 test cases using pytest + pytest-asyncio:
   - One happy path test
   - One error handling test
   
Respond in JSON with keys: skill_name, skill_py, skill_meta, test_py"""
        
        # Call LLM, parse response, return components
        ...
    
    async def _validate_skill(self, skill_path: Path) -> dict:
        """Static analysis: check imports, function signature, banned patterns."""
        ...
    
    async def _run_tests(self, skill_dir: Path) -> dict:
        """Run test_skill.py in a sandboxed subprocess with 30s timeout."""
        ...
    
    async def _register_tool(self, skill_name: str, skill_dir: Path):
        """Hot-register the skill as a callable tool in the coordinator's tool set."""
        ...
    
    async def _update_registry(self, skill_name: str, meta: dict):
        """Update registry.json with new/updated skill entry."""
        ...
```

#### Hot-Registration: Making Generated Skills Callable

**This is the critical piece.** The coordinator's ReAct loop needs to be able to call generated skills the same way it calls any other tool.

**Option A (Recommended): Dynamic tool list injection**

The coordinator already assembles its tool list at the start of each ReAct loop (or at conversation start). Add a step that loads generated skills from the registry:

**File**: `margot-backend/app/routers/chat.py` → `initialize_tools_cache()` (line ~627) / `get_tools_for_query()` (line ~895)

```python
async def _assemble_tools(self) -> list[dict]:
    """Assemble all available tools for the coordinator."""
    tools = []
    
    # Existing tool sources
    tools.extend(await self._get_mcp_tools())      # Desktop Commander, GitHub, Google Cloud
    tools.extend(self._get_custom_tools())           # Web search, voice, etc.
    tools.extend(self._get_browser_lite_tools())     # NEW: Feature 3
    
    # NEW: Load generated skills as tools
    tools.extend(await self._get_generated_skill_tools())
    
    return tools

async def _get_generated_skill_tools(self) -> list[dict]:
    """Load all generated skills as OpenAI-format tool definitions."""
    registry = SkillRegistry.load()
    tools = []
    for skill in registry.active_skills():
        tools.append({
            "type": "function",
            "function": {
                "name": f"skill_{skill.name}",  # Prefix to avoid conflicts
                "description": skill.description,
                "parameters": skill.parameters
            }
        })
    return tools
```

When the coordinator calls a `skill_*` tool, the tool execution handler routes to the generated skill:

```python
async def _execute_tool(self, tool_name: str, arguments: dict) -> str:
    if tool_name.startswith("skill_"):
        skill_name = tool_name[6:]  # Remove "skill_" prefix
        return await SkillExecutor.run(skill_name, arguments)
    # ... existing tool routing
```

**SkillExecutor** — Dynamically imports and runs the skill:

**New file**: `margot-backend/app/services/skill_executor.py`

```python
class SkillExecutor:
    """Safely executes generated skills."""
    
    TIMEOUT = 30  # seconds
    
    @classmethod
    async def run(cls, skill_name: str, arguments: dict) -> str:
        skill_dir = SkillGenerator.GENERATED_SKILLS_DIR / skill_name
        skill_path = skill_dir / "skill.py"
        
        if not skill_path.exists():
            return json.dumps({"error": f"Skill '{skill_name}' not found"})
        
        # Dynamic import with timeout
        spec = importlib.util.spec_from_file_location(f"skill_{skill_name}", skill_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        # Execute with timeout
        try:
            result = await asyncio.wait_for(
                module.execute(**arguments),
                timeout=cls.TIMEOUT
            )
            
            # Update usage stats
            await cls._update_usage(skill_name)
            
            return json.dumps(result, default=str)
        except asyncio.TimeoutError:
            return json.dumps({"error": f"Skill '{skill_name}' timed out after {cls.TIMEOUT}s"})
        except Exception as e:
            return json.dumps({"error": f"Skill execution failed: {str(e)}"})
```

#### Coordinator Prompt Addition

**File**: `margot-backend/prompts/coordinator.txt`

```
SKILL CREATION:
When you encounter a task that no existing tool can handle, and shell commands alone
aren't sufficient, you can create a new reusable skill using the `create_skill` tool.

Use create_skill when:
- A task would benefit from a reusable function (not a one-off command)
- The task involves data transformation, API integration, or complex logic
- You find yourself wishing you had a specific tool that doesn't exist

Do NOT use create_skill when:
- An existing tool already handles the task
- A simple shell command would suffice
- The task is truly one-off and won't recur

When create_skill succeeds, the new skill becomes immediately available as a tool
named "skill_<name>". You can use it in subsequent turns of this conversation
and in all future conversations.

Currently available generated skills:
{generated_skills_summary}
```

#### Startup Loading

**File**: `margot-backend/app/main.py` (or startup hook)

```python
@app.on_event("startup")
async def load_generated_skills():
    """Load all generated skills from disk on server startup."""
    registry = SkillRegistry.load()
    logger.info(f"[SKILLS] Loaded {len(registry.skills)} generated skills")
    for skill in registry.active_skills():
        logger.info(f"[SKILLS]   - skill_{skill.name}: {skill.description}")
```

#### Management API

**File**: `margot-backend/app/routers/generated_skills.py` (new)

```python
@router.get("/generated-skills")        # List all generated skills
@router.get("/generated-skills/{name}")  # Get skill details + source code
@router.delete("/generated-skills/{name}")  # Delete a skill
@router.post("/generated-skills/{name}/test")  # Re-run tests
@router.get("/generated-skills/{name}/usage")  # Usage statistics
```

### Testing

1. Ask Margot "Convert this CSV to JSON: /path/to/file.csv" → Should use existing Desktop Commander. (No skill creation needed.)
2. Ask Margot "Create a tool that can check SSL certificate expiry for any domain" → Should trigger `create_skill`, generate the code, test it, and register it.
3. In a subsequent message, ask "Check the SSL cert for mountainmeadowsystems.com" → Should use the newly created `skill_check_ssl_certificate` tool.
4. Restart the server → The skill should still be available.
5. Ask Margot "What generated skills are available?" → Should list them from the registry.

### Safety Considerations

- **Import whitelist**: Only approved stdlib and third-party modules can be imported.
- **No shell access**: Generated skills cannot use subprocess, os.system, or similar.
- **Sandboxed execution**: Skills run with a 30-second timeout.
- **Static analysis**: Before testing, validate that no banned patterns exist in the code.
- **User visibility**: All generated skills are listed in the management API. Users can inspect source code and delete skills.
- **Versioning**: If a skill already exists, it's versioned (v1, v2, etc.) rather than silently overwritten.

### Rollback

Delete the `generated_skills/` directory and remove the `_get_generated_skill_tools()` call from the coordinator. All existing tools continue to work unchanged.

---

## Feature 2: Proactive / Always-On Behavior

**Priority**: Implement THIRD — depends on Feature 3 (coordinator can execute tools) being stable, and optionally benefits from Feature 1 (can create monitoring skills).

**Goal**: Margot monitors conditions and proactively alerts the user through iOS push notifications and/or desktop notifications, without waiting for a message.

### Current State

- Margot is purely reactive — the chat API waits for a POST request.
- iOS app has APNs integration that is "validated end-to-end with production delivery acceptance."
- All data sources exist (GA4, GSC, GitHub, Gmail) but nothing polls them.
- No scheduler, no cron, no event-driven trigger system.

### Target State

- A background scheduler service runs monitors at configurable intervals.
- Monitors are Python functions that check conditions and return alerts.
- Alerts are delivered via: iOS push (APNs), desktop notification (Tauri), and/or stored for next chat.
- Users can create, edit, enable/disable, and delete monitors via chat or API.
- Built-in monitor templates for common use cases (traffic drops, PR reviews, email digests).

### Architecture

#### Monitor System Overview

```
┌─────────────────────────────────────────────────────────────┐
│                   Scheduler Service                          │
│              (APScheduler / asyncio background tasks)         │
│                                                              │
│  Runs registered monitors at their configured intervals      │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────────┐       │
│  │ GA4 Traffic  │ │ GitHub PRs  │ │ Morning Briefing │       │
│  │ (hourly)     │ │ (30min)     │ │ (daily 7am)      │       │
│  └──────┬──────┘ └──────┬──────┘ └────────┬─────────┘       │
│         │               │                  │                  │
│         ▼               ▼                  ▼                  │
│  ┌──────────────────────────────────────────────────────┐   │
│  │              Alert Dispatcher                         │   │
│  │  • iOS push (APNs)                                   │   │
│  │  • Desktop notification (Tauri event / WebSocket)    │   │
│  │  • Pending alerts queue (shown on next chat)         │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

#### Database Schema

**New migration**: `margot-backend/alembic/versions/XXX_add_monitors_table.py`

```sql
CREATE TABLE monitors (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR NOT NULL DEFAULT 'default',
    name VARCHAR(100) NOT NULL,
    description TEXT,
    monitor_type VARCHAR(50) NOT NULL,  -- 'builtin' or 'custom'
    
    -- Schedule
    schedule_type VARCHAR(20) NOT NULL,  -- 'interval' or 'cron'
    interval_minutes INTEGER,            -- for interval type
    cron_expression VARCHAR(100),        -- for cron type (e.g., "0 7 * * *")
    timezone VARCHAR(50) DEFAULT 'America/New_York',
    
    -- Configuration
    config JSONB NOT NULL DEFAULT '{}',  -- monitor-specific config
    
    -- State
    enabled BOOLEAN DEFAULT TRUE,
    last_run TIMESTAMP WITH TIME ZONE,
    last_result JSONB,                   -- last check result
    consecutive_failures INTEGER DEFAULT 0,
    
    -- Notification preferences
    notify_ios BOOLEAN DEFAULT TRUE,
    notify_desktop BOOLEAN DEFAULT TRUE,
    notify_on_next_chat BOOLEAN DEFAULT TRUE,
    
    -- Metadata
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE monitor_alerts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    monitor_id UUID REFERENCES monitors(id) ON DELETE CASCADE,
    severity VARCHAR(20) NOT NULL,       -- 'info', 'warning', 'critical'
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    data JSONB,                          -- structured alert data
    delivered_ios BOOLEAN DEFAULT FALSE,
    delivered_desktop BOOLEAN DEFAULT FALSE,
    read_in_chat BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

#### Scheduler Service

**New file**: `margot-backend/app/services/scheduler_service.py`

Use APScheduler (already available or easy to add) for reliable scheduling with persistence:

```python
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

class SchedulerService:
    """Manages background monitors and their execution schedule."""
    
    def __init__(self):
        self.scheduler = AsyncIOScheduler()
        self.monitors: dict[str, BaseMonitor] = {}
    
    async def start(self):
        """Load monitors from DB and start scheduler."""
        monitors = await MonitorRepository.get_enabled()
        for monitor_row in monitors:
            await self._schedule_monitor(monitor_row)
        self.scheduler.start()
        logger.info(f"[SCHEDULER] Started with {len(monitors)} active monitors")
    
    async def _schedule_monitor(self, monitor_row):
        """Create trigger and schedule a monitor."""
        monitor = MonitorFactory.create(monitor_row)
        
        if monitor_row.schedule_type == "interval":
            trigger = IntervalTrigger(minutes=monitor_row.interval_minutes)
        else:
            trigger = CronTrigger.from_crontab(
                monitor_row.cron_expression,
                timezone=monitor_row.timezone
            )
        
        self.scheduler.add_job(
            self._run_monitor,
            trigger=trigger,
            id=str(monitor_row.id),
            args=[monitor, monitor_row],
            replace_existing=True
        )
    
    async def _run_monitor(self, monitor: BaseMonitor, monitor_row):
        """Execute a monitor check and dispatch alerts if needed."""
        try:
            result = await asyncio.wait_for(monitor.check(), timeout=120)
            
            if result.should_alert:
                alert = MonitorAlert(
                    monitor_id=monitor_row.id,
                    severity=result.severity,
                    title=result.title,
                    message=result.message,
                    data=result.data
                )
                await AlertRepository.save(alert)
                await AlertDispatcher.dispatch(alert, monitor_row)
            
            # Update monitor state
            await MonitorRepository.update_last_run(
                monitor_row.id,
                result=result.to_dict(),
                reset_failures=result.success
            )
        except Exception as e:
            logger.error(f"[SCHEDULER] Monitor {monitor_row.name} failed: {e}")
            await MonitorRepository.increment_failures(monitor_row.id)
```

#### Built-in Monitors

**New directory**: `margot-backend/app/services/monitors/`

```python
# base.py
class BaseMonitor(ABC):
    @abstractmethod
    async def check(self) -> MonitorResult: ...

@dataclass
class MonitorResult:
    success: bool
    should_alert: bool
    severity: str = "info"      # info, warning, critical
    title: str = ""
    message: str = ""
    data: dict = field(default_factory=dict)

# ga4_traffic.py
class GA4TrafficMonitor(BaseMonitor):
    """Alerts when traffic drops or spikes beyond threshold."""
    
    async def check(self) -> MonitorResult:
        # Use existing Google Cloud MCP tools to fetch GA4 data
        # Compare current period vs previous period
        # Alert if change exceeds configured threshold (e.g., 30% drop)
        ...

# github_pr.py  
class GitHubPRMonitor(BaseMonitor):
    """Alerts about PRs needing review or stale PRs."""
    
    async def check(self) -> MonitorResult:
        # Use existing GitHub MCP tools to check open PRs
        # Alert if any PR has been open > configured threshold (e.g., 3 days)
        ...

# gmail_digest.py
class GmailDigestMonitor(BaseMonitor):
    """Morning email digest — summary of unread emails."""
    
    async def check(self) -> MonitorResult:
        # Use existing Gmail tools to count unread messages
        # Use coordinator (lightweight call) to summarize top emails
        # Return formatted digest
        ...

# website_uptime.py
class WebsiteUptimeMonitor(BaseMonitor):
    """Checks if configured websites are responding."""
    
    async def check(self) -> MonitorResult:
        # Simple HTTP GET with timeout
        # Alert if response code != 200 or timeout
        ...

# custom_llm.py
class CustomLLMMonitor(BaseMonitor):
    """User-defined monitor: runs an LLM query with tool access."""
    
    async def check(self) -> MonitorResult:
        # Execute a coordinator-style query (mini ReAct loop)
        # User provides the natural language condition to check
        # Example: "Check if any Gate Depot pages have PSI score below 50"
        ...
```

#### Alert Dispatcher

**New file**: `margot-backend/app/services/alert_dispatcher.py`

```python
class AlertDispatcher:
    """Routes alerts to configured notification channels."""
    
    @classmethod
    async def dispatch(cls, alert: MonitorAlert, monitor_row):
        tasks = []
        
        if monitor_row.notify_ios:
            tasks.append(cls._send_ios_push(alert))
        
        if monitor_row.notify_desktop:
            tasks.append(cls._send_desktop_notification(alert))
        
        if monitor_row.notify_on_next_chat:
            # Already saved to DB — will be fetched on next chat
            pass
        
        await asyncio.gather(*tasks, return_exceptions=True)
    
    @classmethod
    async def _send_ios_push(cls, alert: MonitorAlert):
        """Send via APNs (existing infrastructure)."""
        # Use existing APNs service from the iOS notification pipeline
        # Payload: { "aps": { "alert": { "title": ..., "body": ... } } }
        ...
    
    @classmethod
    async def _send_desktop_notification(cls, alert: MonitorAlert):
        """Send via WebSocket to connected Tauri clients."""
        # Use existing SSE/WebSocket connection if available
        # Or store for next connection
        ...
```

#### Chat Integration — Pending Alerts

When a user starts a new chat or sends a message, check for unread alerts:

**File**: `margot-backend/app/routers/chat.py` → inject before `messages[N]` (the user query) to preserve prompt cache

```python
async def _build_context(self, message, conversation_id):
    context = await super()._build_context(message, conversation_id)
    
    # Check for pending alerts
    pending = await AlertRepository.get_unread(user_id=self.user_id)
    if pending:
        alert_summary = self._format_pending_alerts(pending)
        context["system_addendum"] = f"""
PENDING ALERTS (proactive monitoring detected these since your last message):
{alert_summary}

Mention relevant alerts naturally if they relate to the user's current query.
If the user's message is unrelated, briefly mention: "By the way, I noticed [alert summary]."
After mentioning alerts, mark them as read.
"""
        # Mark as delivered in chat
        await AlertRepository.mark_read(
            [a.id for a in pending]
        )
    
    return context
```

#### Coordinator Tools for Monitor Management

**New file**: `margot-backend/app/mcp/tools/monitor_tools.py`

Register these as coordinator tools so users can manage monitors via natural language:

```python
MONITOR_TOOLS = [
    {
        "name": "create_monitor",
        "description": "Create a new proactive monitor that checks conditions at regular intervals and alerts the user.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Short name for the monitor"},
                "description": {"type": "string", "description": "What this monitor checks"},
                "monitor_type": {
                    "type": "string",
                    "enum": ["ga4_traffic", "github_pr", "gmail_digest", "website_uptime", "custom"],
                    "description": "Type of monitor"
                },
                "schedule": {
                    "type": "string",
                    "description": "How often to check. Examples: 'every 30 minutes', 'daily at 7am', 'hourly'"
                },
                "config": {
                    "type": "object",
                    "description": "Monitor-specific configuration (thresholds, URLs, etc.)"
                }
            },
            "required": ["name", "monitor_type", "schedule"]
        }
    },
    {
        "name": "list_monitors",
        "description": "List all configured monitors and their status",
        "parameters": {"type": "object", "properties": {}}
    },
    {
        "name": "toggle_monitor",
        "description": "Enable or disable a monitor",
        "parameters": {
            "type": "object",
            "properties": {
                "monitor_name": {"type": "string"},
                "enabled": {"type": "boolean"}
            },
            "required": ["monitor_name", "enabled"]
        }
    },
    {
        "name": "delete_monitor",
        "description": "Delete a monitor permanently",
        "parameters": {
            "type": "object",
            "properties": {
                "monitor_name": {"type": "string"}
            },
            "required": ["monitor_name"]
        }
    }
]
```

#### Example User Interactions

```
User: "Alert me if GA4 traffic for Gate Depot drops more than 30% day over day"

Margot: I'll set that up for you. Creating a GA4 traffic monitor that checks hourly.
[calls create_monitor with type=ga4_traffic, schedule="every 60 minutes",
 config={"property": "gate-depot", "metric": "sessions", "threshold_pct": 30, "direction": "drop"}]

Done! Monitor "Gate Depot Traffic Alert" is now active. I'll check every hour and push
a notification to your phone if sessions drop more than 30% compared to the same hour
yesterday.
```

```
User: "Give me a morning briefing every day at 7am with email summary, calendar, and any PRs"

Margot: Setting up your morning briefing.
[calls create_monitor with type=custom, schedule="cron: 0 7 * * *",
 config={"tasks": ["gmail_digest", "calendar_today", "github_open_prs"]}]

Your morning briefing is set for 7:00 AM ET daily. I'll summarize your unread emails,
today's calendar, and any open PRs needing attention. You'll get a push notification
and I'll have the full briefing ready when you open our chat.
```

### Implementation Order

1. Database migration (monitors + monitor_alerts tables)
2. Base monitor framework (BaseMonitor, MonitorResult, MonitorFactory)
3. Scheduler service with APScheduler integration
4. Alert dispatcher (APNs + pending alerts in chat)
5. Built-in monitors (start with website_uptime as simplest, then GA4, GitHub, Gmail)
6. Coordinator tools for monitor CRUD
7. Chat integration (pending alerts shown on next message)
8. Desktop notification integration (Tauri WebSocket events)

### Dependencies

- `pip install apscheduler` (or use built-in asyncio task scheduling for simpler approach)
- Existing APNs infrastructure (already validated)
- Existing Google Cloud, GitHub, Gmail MCP tools

### Testing

1. Create a website uptime monitor for mountainmeadowsystems.com, set to check every 1 minute (for testing). Verify it runs and logs results.
2. Temporarily change the URL to a non-existent domain. Verify an alert is generated and delivered via APNs.
3. Start a new chat conversation. Verify the pending alert appears in context.
4. Create a morning briefing monitor. Manually trigger it via API and verify the output.
5. Ask Margot "What monitors are running?" → Should list active monitors with last run status.

### Rollback

The scheduler service is a self-contained background process. Setting `ENABLE_SCHEDULER=false` in .env disables it entirely. All existing functionality continues unchanged. The monitors table can be dropped if needed.

---

## Implementation Sequence

### Day 1-2: Feature 3 — Unrestricted Computer Use
- Update coordinator prompt with tiered tool selection
- Register browser lite tools in coordinator's always-available set  
- Add shell safety guardrails
- Test extensively with varied queries
- **Milestone**: Margot uses shell commands and browser navigation as fallbacks without any toggles

### Day 3-4: Feature 1 — Self-Extending Skills
- Create `generated_skills/` directory structure
- Implement SkillGenerator pipeline (generate → test → validate → register)
- Implement SkillExecutor for runtime execution
- Wire up hot-registration in coordinator tool assembly
- Add `create_skill` as a coordinator tool
- Test end-to-end: ask for a skill → it's created → use it
- **Milestone**: Margot creates and uses a new tool in a single conversation

### Day 5-6: Feature 2 — Proactive Behavior  
- Database migration for monitors/alerts
- Implement scheduler service with APScheduler
- Build 2-3 built-in monitors (uptime, GA4 traffic, GitHub PRs)
- Alert dispatcher (APNs + chat pending)
- Monitor CRUD tools for coordinator
- Chat integration for pending alerts
- **Milestone**: Margot sends an unprompted push notification about a monitored condition

### Day 7: Integration Testing & Polish
- Test all three features working together
- Example: Margot detects a traffic drop (Feature 2) → user asks "can you check what changed?" → Margot uses browser to check the site (Feature 3) → creates a monitoring skill to track specific pages (Feature 1)
- Update agents.md with new architecture
- Update README.md

---

## Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Grok over-uses shell for tasks with specific tools | Medium | Low | Explicit priority ordering in prompt; monitor tool selection logs |
| Generated skills have bugs in production | Medium | Medium | Sandboxed execution, 30s timeout, import whitelist, tests required |
| Scheduler overwhelms system resources | Low | High | Max concurrent monitors limit, backoff on failures, resource monitoring |
| APNs delivery failures | Low | Low | Fallback to pending-in-chat; APNs already validated |
| Browser lite tools called when Chrome not running | High | Low | Graceful error message; coordinator falls back to web_search |
| Cost increase from monitor LLM calls | Medium | Medium | Use cheap models for monitors; configurable intervals; daily cost cap |
