# LOBSTER-05: Skill Executor & Hot-Registration

**Feature**: Self-Extending Skills  
**Priority**: P1  
**Est. Time**: 4-6 hours  
**Dependencies**: LOBSTER-04

---

## Architecture Review — Tool Assembly Path (February 16, 2026)

The tool assembly path is now fully traced. Key findings for this ticket:

**Tool cache is a global list.** `_TOOLS_CACHE` in `chat.py` is a flat list of OpenAI-format tool dicts built once at startup by `initialize_tools_cache()` (line 627). `get_tools_for_query()` (line 895) returns this list as-is — no per-request filtering.

**Hot-registration is simpler than expected.** To make a new skill immediately available:
1. Append the OpenAI-format tool dict to `_TOOLS_CACHE` (the global)
2. Add routing in `execute_tool_call()` (line 1414) — but since all generated skills share the `skill_` prefix, a single `elif tool_name.startswith("skill_"):` branch handles all of them

The next ReAct iteration automatically picks up the updated `_TOOLS_CACHE`. No loop restart needed, no tool list refresh required.

**Dispatch pattern:** `execute_tool_call()` at chat.py:1414 is a prefix-based if/elif chain. Add:
```python
elif function_name.startswith("skill_"):
    skill_name = function_name[6:]  # Remove "skill_" prefix
    return await SkillExecutor.run(skill_name, arguments)
```

**Skill unloading:** To remove a skill, remove its dict from `_TOOLS_CACHE` and `SkillExecutor.invalidate_cache(skill_name)`. The coordinator won't see it on next request.

**Critical constraint: Generated skills MUST be stateless pure functions.** Python's `importlib` caches modules. If a skill is overwritten (regenerated), the executor uses `st_mtime` in the cache key to detect changes — but skills with global state, class instances, or circular imports will break on reload.

---

## Problem

LOBSTER-04 generates and persists skills to disk. But skills aren't callable yet — the coordinator can't execute them. We need a runtime executor that dynamically loads skill modules and a registration system that adds them to the coordinator's tool set.

## Goal

- Skills in `generated_skills/` are loaded as callable tools on server startup
- New skills created at runtime are immediately available without restart
- Skill execution is sandboxed with timeouts and error handling
- Skills appear in the coordinator's tool list with `skill_` prefix

## Implementation

### Step 1: Skill Executor

**New file**: `margot-backend/app/services/skill_executor.py`

```python
"""
Runtime executor for generated skills.
Dynamically imports and runs skill modules with sandboxing.
"""

import asyncio
import importlib.util
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

GENERATED_SKILLS_DIR = Path(__file__).parent.parent.parent / "generated_skills"
EXECUTION_TIMEOUT = 30  # seconds


class SkillExecutor:
    """Safely executes generated skills by dynamic import."""
    
    # Cache loaded modules to avoid re-importing on every call
    _module_cache: dict[str, Any] = {}
    
    @classmethod
    async def run(cls, skill_name: str, arguments: dict) -> str:
        """
        Execute a generated skill and return JSON result.
        
        Args:
            skill_name: Name of the skill (without skill_ prefix)
            arguments: Tool call arguments to pass to execute()
            
        Returns:
            JSON string with execution result
        """
        skill_dir = GENERATED_SKILLS_DIR / skill_name
        skill_path = skill_dir / "skill.py"
        
        if not skill_path.exists():
            return json.dumps({
                "success": False,
                "error": f"Skill '{skill_name}' not found at {skill_path}"
            })
        
        # Load or get cached module
        try:
            module = cls._load_module(skill_name, skill_path)
        except Exception as e:
            logger.error(f"[SKILL-EXEC] Failed to load skill '{skill_name}': {e}")
            return json.dumps({
                "success": False,
                "error": f"Failed to load skill: {str(e)}"
            })
        
        # Verify execute function exists
        if not hasattr(module, "execute"):
            return json.dumps({
                "success": False,
                "error": f"Skill '{skill_name}' missing execute() function"
            })
        
        # Execute with timeout
        try:
            execute_fn = module.execute
            
            # Handle both async and sync functions
            if asyncio.iscoroutinefunction(execute_fn):
                result = await asyncio.wait_for(
                    execute_fn(**arguments),
                    timeout=EXECUTION_TIMEOUT
                )
            else:
                # Run sync function in thread pool to not block event loop
                result = await asyncio.wait_for(
                    asyncio.get_event_loop().run_in_executor(
                        None, lambda: execute_fn(**arguments)
                    ),
                    timeout=EXECUTION_TIMEOUT
                )
            
            # Update usage stats
            await cls._update_usage(skill_name)
            
            logger.info(f"[SKILL-EXEC] ✅ Skill '{skill_name}' executed successfully")
            return json.dumps(result, default=str)
            
        except asyncio.TimeoutError:
            logger.warning(f"[SKILL-EXEC] Skill '{skill_name}' timed out after {EXECUTION_TIMEOUT}s")
            return json.dumps({
                "success": False,
                "error": f"Skill execution timed out after {EXECUTION_TIMEOUT} seconds"
            })
        except TypeError as e:
            # Common: wrong arguments passed
            logger.error(f"[SKILL-EXEC] Argument error for '{skill_name}': {e}")
            return json.dumps({
                "success": False,
                "error": f"Invalid arguments: {str(e)}. Check the skill's parameter schema."
            })
        except Exception as e:
            logger.error(f"[SKILL-EXEC] Skill '{skill_name}' failed: {e}")
            return json.dumps({
                "success": False,
                "error": f"Execution failed: {str(e)}"
            })
    
    @classmethod
    def _load_module(cls, skill_name: str, skill_path: Path):
        """Dynamically import a skill module. Uses cache for repeated calls."""
        cache_key = f"{skill_name}:{skill_path.stat().st_mtime}"
        
        if cache_key in cls._module_cache:
            return cls._module_cache[cache_key]
        
        # Clear old versions of this skill from cache
        cls._module_cache = {
            k: v for k, v in cls._module_cache.items()
            if not k.startswith(f"{skill_name}:")
        }
        
        spec = importlib.util.spec_from_file_location(
            f"generated_skill_{skill_name}",
            skill_path
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        cls._module_cache[cache_key] = module
        return module
    
    @classmethod
    def invalidate_cache(cls, skill_name: str = None):
        """Clear module cache. Call after skill update/deletion."""
        if skill_name:
            cls._module_cache = {
                k: v for k, v in cls._module_cache.items()
                if not k.startswith(f"{skill_name}:")
            }
        else:
            cls._module_cache.clear()
    
    @classmethod
    async def _update_usage(cls, skill_name: str):
        """Update usage count and last_used timestamp in registry."""
        try:
            registry_path = GENERATED_SKILLS_DIR / "registry.json"
            registry = json.loads(registry_path.read_text())
            
            if skill_name in registry["skills"]:
                registry["skills"][skill_name]["usage_count"] = \
                    registry["skills"][skill_name].get("usage_count", 0) + 1
                registry["skills"][skill_name]["last_used"] = \
                    datetime.now(timezone.utc).isoformat()
                registry_path.write_text(json.dumps(registry, indent=2, default=str))
        except Exception as e:
            logger.warning(f"[SKILL-EXEC] Failed to update usage stats: {e}")
```

### Step 2: Skill Registry (Tool Definitions)

**New file**: `margot-backend/app/services/skill_registry.py`

```python
"""
Registry for generated skills — provides tool definitions for the coordinator.
"""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

GENERATED_SKILLS_DIR = Path(__file__).parent.parent.parent / "generated_skills"
REGISTRY_FILE = GENERATED_SKILLS_DIR / "registry.json"


class SkillRegistry:
    """Manages the registry of generated skills and provides tool definitions."""
    
    @classmethod
    def get_tool_definitions(cls) -> list[dict]:
        """
        Return all generated skills as OpenAI-format tool definitions.
        These get added to the coordinator's tool set.
        """
        registry = cls._load()
        tools = []
        
        for skill_name, meta in registry.get("skills", {}).items():
            # Skip skills with failed tests
            if meta.get("test_status") != "passed":
                continue
            
            # Verify skill file actually exists
            skill_path = GENERATED_SKILLS_DIR / skill_name / "skill.py"
            if not skill_path.exists():
                logger.warning(f"[SKILL-REG] Skill '{skill_name}' in registry but missing from disk")
                continue
            
            tools.append({
                "type": "function",
                "function": {
                    "name": f"skill_{skill_name}",
                    "description": meta.get("description", f"Generated skill: {skill_name}"),
                    "parameters": meta.get("parameters", {"type": "object", "properties": {}})
                }
            })
        
        return tools
    
    @classmethod
    def get_skill_summary(cls) -> str:
        """
        Return a human-readable summary of available generated skills.
        Used in coordinator prompt for context.
        """
        registry = cls._load()
        skills = registry.get("skills", {})
        
        if not skills:
            return "No generated skills available yet. Use create_skill to create new tools."
        
        lines = []
        for name, meta in skills.items():
            status = "✅" if meta.get("test_status") == "passed" else "❌"
            usage = meta.get("usage_count", 0)
            lines.append(f"- skill_{name}: {meta.get('description', 'No description')} {status} (used {usage}x)")
        
        return "\n".join(lines)
    
    @classmethod
    def skill_exists(cls, skill_name: str) -> bool:
        """Check if a skill exists in the registry."""
        registry = cls._load()
        return skill_name in registry.get("skills", {})
    
    @classmethod
    def _load(cls) -> dict:
        if REGISTRY_FILE.exists():
            try:
                return json.loads(REGISTRY_FILE.read_text())
            except json.JSONDecodeError:
                logger.error("[SKILL-REG] Corrupted registry.json")
                return {"skills": {}, "version": 1}
        return {"skills": {}, "version": 1}
```

### Step 3: Startup Loading — Wire into `chat.py:initialize_tools_cache()`

**File**: `margot-backend/app/routers/chat.py`

In `initialize_tools_cache()` (line 627), after the existing tool sources (around line 860, before `_TOOLS_CACHE = tools` at line 870):

```python
from app.services.skill_registry import SkillRegistry

# In initialize_tools_cache(), before _TOOLS_CACHE = tools:
try:
    generated_skill_tools = SkillRegistry.get_tool_definitions()
    tools.extend(generated_skill_tools)
    logger.info(f"[TOOLS] Loaded {len(generated_skill_tools)} generated skills")
    for tool in generated_skill_tools:
        logger.info(f"[TOOLS]   - {tool['function']['name']}: {tool['function']['description'][:60]}")
except Exception as e:
    logger.warning(f"[TOOLS] Failed to load generated skills: {e}")
```

Also add dispatch routing in `execute_tool_call()` (line 1414):

```python
# In execute_tool_call(), add:
elif function_name.startswith("skill_"):
    from app.services.skill_executor import SkillExecutor
    skill_name = function_name[6:]  # Remove "skill_" prefix
    return await SkillExecutor.run(skill_name, arguments)
```

Add display name entry in `TOOL_DISPLAY_NAMES` (line 386) — use a dynamic lookup since skill names are runtime-generated:

```python
# In the tool display name lookup logic, add a fallback:
if function_name.startswith("skill_"):
    display_name = f"Generated Skill: {function_name[6:]}"
```

### Step 4: Management API

**New file**: `margot-backend/app/routers/generated_skills.py`

```python
"""API endpoints for managing generated skills."""

from fastapi import APIRouter, HTTPException
from app.services.skill_generator import SkillGenerator
from app.services.skill_registry import SkillRegistry
from app.services.skill_executor import SkillExecutor

router = APIRouter(prefix="/api/generated-skills", tags=["generated-skills"])

@router.get("/")
async def list_skills():
    """List all generated skills."""
    generator = SkillGenerator()
    return generator.get_all_skills()

@router.get("/{skill_name}")
async def get_skill(skill_name: str):
    """Get skill details including source code."""
    from pathlib import Path
    skill_dir = Path("generated_skills") / skill_name
    if not skill_dir.exists():
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")
    
    return {
        "name": skill_name,
        "code": (skill_dir / "skill.py").read_text(),
        "meta": json.loads((skill_dir / "skill_meta.json").read_text()),
        "tests": (skill_dir / "test_skill.py").read_text() if (skill_dir / "test_skill.py").exists() else None
    }

@router.delete("/{skill_name}")
async def delete_skill(skill_name: str):
    """Delete a generated skill."""
    generator = SkillGenerator()
    if generator.delete_skill(skill_name):
        SkillExecutor.invalidate_cache(skill_name)
        return {"deleted": True, "skill_name": skill_name}
    raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")

@router.post("/{skill_name}/test")
async def retest_skill(skill_name: str):
    """Re-run tests for a skill."""
    generator = SkillGenerator()
    skill_dir = Path("generated_skills") / skill_name
    if not skill_dir.exists():
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")
    
    result = await generator._run_tests(skill_dir)
    return result
```

Register the router in `app/main.py`:
```python
from app.routers.generated_skills import router as generated_skills_router
app.include_router(generated_skills_router)
```

## Files Created

- `margot-backend/app/services/skill_executor.py` — Runtime execution with sandboxing
- `margot-backend/app/services/skill_registry.py` — Tool definition provider
- `margot-backend/app/routers/generated_skills.py` — Management API

## Files Modified

- `margot-backend/app/main.py` — Register router, add startup skill loading

## Testing

1. Manually create a test skill in `generated_skills/test_echo/`:
   - `skill.py`: Simple echo function
   - `skill_meta.json`: Valid schema
   - Update `registry.json`
2. Start server → verify skill appears in startup logs
3. Call `SkillExecutor.run("test_echo", {"text": "hello"})` → verify it returns result
4. Call `GET /api/generated-skills/` → verify skill listed
5. Call `DELETE /api/generated-skills/test_echo` → verify cleanup

## Success Criteria

- [ ] Skills load from disk on server startup
- [ ] SkillExecutor dynamically imports and runs skills
- [ ] Timeout protection works (test with a `sleep(60)` skill)
- [ ] Module cache invalidation works on skill update/deletion
- [ ] Management API provides full CRUD
- [ ] Usage statistics update on each execution
