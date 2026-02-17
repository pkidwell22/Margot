# LOBSTER-04: Skill Generator Pipeline

**Feature**: Self-Extending Skills  
**Priority**: P1  
**Est. Time**: 6-8 hours  
**Dependencies**: LOBSTER-01 (coordinator can use shell for testing)

---

## Sprint Risk — Codex Audit Finding

**LOBSTER-04, 05, and 06 are the highest-risk tickets in this sprint.** The generated skills system is entirely greenfield — there is no `skill_generator.py`, `skill_executor.py`, `skill_registry.py`, or `generated_skills/` directory in the current codebase. The existing `/api/skills` endpoint (`routers/skills.py`) serves Skills V2 markdown files and is a completely different system.

This means these three tickets have no existing code to extend, no established patterns to follow for this feature, and no existing test infrastructure. Each one builds from scratch. If LOBSTER-04 runs into issues (e.g., LLM service interface mismatch, subprocess sandboxing problems, import validation edge cases), it blocks both 05 and 06.

**Mitigation**: Claude Code should verify the `llm_service.py` call interface and `asyncio.create_subprocess_exec` behavior in the Margot environment before writing the full pipeline. A minimal smoke test (generate one trivial skill) should be the first checkpoint.

---

## Problem

Margot's capabilities are static — every tool must be manually coded, tested, and deployed. When the coordinator encounters a task with no matching tool, it can only answer from knowledge or suggest the user do it themselves. OpenClaw agents autonomously write new executable skills when they hit a capability gap.

## Goal

Build the core pipeline that generates executable Python skills from natural language descriptions: LLM writes code → static validation → sandbox testing → persist to disk.

This ticket covers the **generation and validation** pipeline. LOBSTER-05 handles execution and hot-registration. LOBSTER-06 wires it into the coordinator.

## Architecture

### Directory Structure

```
margot-backend/
├── generated_skills/           # NEW — auto-generated skill storage
│   ├── registry.json           # Manifest of all generated skills
│   └── <skill_name>/
│       ├── skill.py            # The executable function
│       ├── skill_meta.json     # Tool schema (name, description, parameters)
│       └── test_skill.py       # Auto-generated test
├── app/
│   └── services/
│       ├── skill_generator.py  # NEW — generation pipeline
│       └── skill_validator.py  # NEW — static analysis
```

### Skill File Format

Every generated skill has the same structure:

**skill.py** — Must follow this exact contract:
```python
"""
Auto-generated skill: <name>
Created: <timestamp>
Description: <what it does>
"""

async def execute(**kwargs) -> dict:
    """
    <Docstring describing the function>
    
    Returns:
        dict with at least a "success" key (bool)
    """
    try:
        # ... skill logic ...
        return {"success": True, "result": ...}
    except Exception as e:
        return {"success": False, "error": str(e)}
```

**skill_meta.json** — OpenAI-compatible tool schema:
```json
{
    "name": "skill_name_snake_case",
    "description": "One clear sentence describing what this skill does.",
    "parameters": {
        "type": "object",
        "properties": {
            "param1": {"type": "string", "description": "..."},
            "param2": {"type": "integer", "description": "..."}
        },
        "required": ["param1"]
    },
    "created_at": "2026-02-16T14:30:00Z",
    "version": 1,
    "tags": ["category1", "category2"],
    "test_status": "passed",
    "usage_count": 0,
    "last_used": null
}
```

**test_skill.py** — pytest-compatible tests:
```python
import pytest
from skill import execute

@pytest.mark.asyncio
async def test_happy_path():
    result = await execute(param1="test_value")
    assert result["success"] is True

@pytest.mark.asyncio  
async def test_error_handling():
    result = await execute(param1="")
    assert "error" in result or result["success"] is False
```

## Implementation

### Step 0: Add Feature Flag

**File:** `margot-backend/app/config.py`

Add alongside the existing heartbeat flags:
```python
enable_generated_skills: bool = False  # Gate LOBSTER-04/05/06 generated skills pipeline
```

All generated-skills tool registration in LOBSTER-05/06 should be gated by this flag. The pipeline itself (this ticket) can run unconditionally since it's only invoked when the coordinator calls `create_skill`, which won't exist in the tool cache unless the flag is on.

### Step 1: Create the Generated Skills Directory

```bash
mkdir -p margot-backend/generated_skills
echo '{"skills": {}, "version": 1}' > margot-backend/generated_skills/registry.json
```

Add `generated_skills/` to `.gitignore` (these are runtime-generated, not source code):
```
# Generated skills (auto-created at runtime)
generated_skills/*/
!generated_skills/registry.json
```

### Step 2: Implement Skill Validator

**New file**: `margot-backend/app/services/skill_validator.py`

```python
"""
Static analysis for generated skill code.
Validates safety, structure, and contract compliance before testing.
"""

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# Modules that are allowed in generated skills
ALLOWED_STDLIB = {
    "json", "csv", "re", "datetime", "math", "statistics",
    "pathlib", "collections", "itertools", "functools",
    "urllib.parse", "base64", "hashlib", "textwrap",
    "html", "xml.etree.ElementTree", "typing",
    "dataclasses", "enum", "io", "string", "decimal",
    "fractions", "random", "uuid", "copy", "operator",
    "contextlib", "abc",
}

ALLOWED_THIRDPARTY = {
    "httpx", "aiohttp",          # Async HTTP
    "bs4", "beautifulsoup4",     # HTML parsing
    "pydantic",                  # Data validation
    "PIL", "Pillow",             # Image processing
    "yaml", "pyyaml",           # YAML parsing
    "toml",                      # TOML parsing
}

# Patterns that are NEVER allowed
BANNED_PATTERNS = [
    r"\bos\.system\b",
    r"\bsubprocess\b",
    r"\b__import__\b",
    r"\beval\s*\(",
    r"\bexec\s*\(",
    r"\bcompile\s*\(",
    r"\bglobals\s*\(",
    r"\blocals\s*\(",
    r"\bgetattr\s*\(.+,\s*['\"]__",    # getattr for dunder access
    r"\bsetattr\b",
    r"\bdelattr\b",
    r"\bopen\s*\(.*(w|a|x)\b",         # File writes (allow read-only)
    r"\bshutil\.rmtree\b",
    r"\bos\.remove\b",
    r"\bos\.unlink\b",
    r"\bos\.rmdir\b",
    r"\bPathlib.*\.unlink\b",
    r"\b\.unlink\s*\(",
    r"\bsocket\b",                       # Raw socket access
    r"\bctypes\b",                       # C-level access
    r"\bpickle\b",                       # Deserialization attacks
    r"\bshelve\b",
    r"\bfrom\s+app\b",                   # Block access to Margot internals (infinite loop prevention)
    r"\bimport\s+app\b",                  # Block access to Margot internals
]


def validate_skill_code(code: str) -> ValidationResult:
    """
    Validate generated skill code for safety and contract compliance.
    
    Checks:
    1. Syntax is valid Python
    2. Has async def execute(**kwargs) -> dict function
    3. No banned imports or patterns
    4. Only allowed modules imported
    5. Function returns dict
    """
    result = ValidationResult(valid=True)
    
    # Check 1: Valid Python syntax
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        result.valid = False
        result.errors.append(f"Syntax error: {e}")
        return result
    
    # Check 2: Has execute function with correct signature
    has_execute = False
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "execute":
            has_execute = True
            # Verify it has a return annotation or returns dict
            break
        if isinstance(node, ast.FunctionDef) and node.name == "execute":
            result.warnings.append("execute() should be 'async def', not 'def'. Will still work but may block.")
            has_execute = True
            break
    
    if not has_execute:
        result.valid = False
        result.errors.append("Missing required function: async def execute(**kwargs) -> dict")
        return result
    
    # Check 3: Banned patterns (regex on raw code)
    for pattern in BANNED_PATTERNS:
        matches = re.findall(pattern, code)
        if matches:
            result.valid = False
            result.errors.append(f"Banned pattern found: {pattern} (matches: {matches[:3]})")
    
    # Check 4: Import validation (AST-based)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                module_root = alias.name.split(".")[0]
                if module_root not in ALLOWED_STDLIB and module_root not in ALLOWED_THIRDPARTY:
                    result.valid = False
                    result.errors.append(f"Disallowed import: {alias.name}")
        
        if isinstance(node, ast.ImportFrom):
            if node.module:
                module_root = node.module.split(".")[0]
                if module_root not in ALLOWED_STDLIB and module_root not in ALLOWED_THIRDPARTY:
                    result.valid = False
                    result.errors.append(f"Disallowed import: from {node.module}")
    
    return result


def validate_skill_meta(meta: dict) -> ValidationResult:
    """Validate skill metadata schema."""
    result = ValidationResult(valid=True)
    
    required_fields = ["name", "description", "parameters"]
    for field in required_fields:
        if field not in meta:
            result.valid = False
            result.errors.append(f"Missing required field: {field}")
    
    if "name" in meta:
        if not re.match(r"^[a-z][a-z0-9_]*$", meta["name"]):
            result.valid = False
            result.errors.append(f"Invalid skill name: {meta['name']}. Must be snake_case.")
    
    if "parameters" in meta:
        params = meta["parameters"]
        if not isinstance(params, dict) or params.get("type") != "object":
            result.valid = False
            result.errors.append("parameters must be a JSON Schema object with type: 'object'")
    
    return result
```

### Step 3: Implement Skill Generator

**New file**: `margot-backend/app/services/skill_generator.py`

```python
"""
Skill generation pipeline.
Generates, validates, tests, and persists new executable skills.
"""

import asyncio
import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.services.skill_validator import validate_skill_code, validate_skill_meta
from app.services.llm_service import call_llm  # Use existing LLM service

logger = logging.getLogger(__name__)

GENERATED_SKILLS_DIR = Path(__file__).parent.parent.parent / "generated_skills"
REGISTRY_FILE = GENERATED_SKILLS_DIR / "registry.json"

# LLM prompt for skill generation
SKILL_GEN_PROMPT = """You are a Python skill generator for an AI assistant called Margot.

Generate a Python skill for the following task:

{description}

You must produce a JSON response with exactly these keys:

1. "skill_name": snake_case name (e.g., "check_ssl_expiry", "convert_csv_to_json")

2. "skill_py": A Python module string containing an async function with this EXACT signature:
   
   async def execute(**kwargs) -> dict:
   
   Rules:
   - Must return a dict with at least a "success" key (bool)
   - Must handle ALL errors internally (try/except, return error dict, never raise)
   - Must include a docstring with Args and Returns
   - Only these stdlib imports: {allowed_stdlib}
   - Only these third-party imports: {allowed_thirdparty}
   - NEVER use: os.system, subprocess, eval, exec, __import__, open() for writing
   - For HTTP requests, use httpx (async): `import httpx; async with httpx.AsyncClient() as client: ...`
   - For file reading, use pathlib: `from pathlib import Path; content = Path(path).read_text()`

3. "skill_meta": A JSON object with:
   - "name": same as skill_name
   - "description": One clear sentence
   - "parameters": JSON Schema object defining the function's parameters
   - "tags": list of category strings

4. "test_py": A pytest module string with at least 2 tests:
   - One happy-path test
   - One error-handling test
   - Use pytest.mark.asyncio for async tests
   - Import from skill: `from skill import execute`

Respond with ONLY valid JSON. No markdown, no backticks, no explanation."""


class SkillGenerator:
    """Generates, validates, tests, and persists executable skills."""
    
    def __init__(self):
        GENERATED_SKILLS_DIR.mkdir(exist_ok=True)
        if not REGISTRY_FILE.exists():
            REGISTRY_FILE.write_text(json.dumps({"skills": {}, "version": 1}))
    
    async def create_skill(
        self,
        description: str,
        model: str = "openai/gpt-4o-mini",
        test_timeout: int = 30
    ) -> dict:
        """
        Full pipeline: generate → validate → test → persist.
        
        Returns dict with success status and details.
        """
        logger.info(f"[SKILL-GEN] Creating skill: {description[:100]}...")
        
        # Step 1: Generate code via LLM
        try:
            generated = await self._generate_code(description, model)
        except Exception as e:
            logger.error(f"[SKILL-GEN] Code generation failed: {e}")
            return {"success": False, "error": f"Code generation failed: {str(e)}"}
        
        skill_name = generated["skill_name"]
        logger.info(f"[SKILL-GEN] Generated skill: {skill_name}")
        
        # Step 2: Validate code (static analysis)
        code_validation = validate_skill_code(generated["skill_py"])
        if not code_validation.valid:
            logger.warning(f"[SKILL-GEN] Validation failed: {code_validation.errors}")
            return {
                "success": False,
                "error": f"Code validation failed: {'; '.join(code_validation.errors)}",
                "skill_name": skill_name
            }
        
        meta_validation = validate_skill_meta(generated["skill_meta"])
        if not meta_validation.valid:
            logger.warning(f"[SKILL-GEN] Meta validation failed: {meta_validation.errors}")
            return {
                "success": False,
                "error": f"Schema validation failed: {'; '.join(meta_validation.errors)}",
                "skill_name": skill_name
            }
        
        # Step 3: Write to temp directory
        temp_dir = GENERATED_SKILLS_DIR / f".tmp_{skill_name}"
        temp_dir.mkdir(exist_ok=True)
        try:
            (temp_dir / "skill.py").write_text(generated["skill_py"])
            (temp_dir / "skill_meta.json").write_text(
                json.dumps(generated["skill_meta"], indent=2)
            )
            (temp_dir / "test_skill.py").write_text(generated["test_py"])
        except Exception as e:
            shutil.rmtree(temp_dir, ignore_errors=True)
            return {"success": False, "error": f"Failed to write files: {str(e)}"}
        
        # Step 4: Run tests in sandbox
        test_result = await self._run_tests(temp_dir, timeout=test_timeout)
        if not test_result["passed"]:
            logger.warning(f"[SKILL-GEN] Tests failed for {skill_name}: {test_result['output']}")
            shutil.rmtree(temp_dir, ignore_errors=True)
            return {
                "success": False,
                "error": f"Tests failed: {test_result['output'][:500]}",
                "skill_name": skill_name
            }
        
        # Step 5: Move to permanent location
        final_dir = GENERATED_SKILLS_DIR / skill_name
        if final_dir.exists():
            # Version increment
            version = self._get_next_version(skill_name)
            generated["skill_meta"]["version"] = version
            (temp_dir / "skill_meta.json").write_text(
                json.dumps(generated["skill_meta"], indent=2)
            )
            shutil.rmtree(final_dir)
        
        temp_dir.rename(final_dir)
        
        # Step 6: Update registry
        meta = generated["skill_meta"]
        meta["test_status"] = "passed"
        meta["created_at"] = datetime.now(timezone.utc).isoformat()
        meta["usage_count"] = 0
        meta["last_used"] = None
        self._update_registry(skill_name, meta)
        
        logger.info(f"[SKILL-GEN] ✅ Skill '{skill_name}' created and persisted")
        
        return {
            "success": True,
            "skill_name": skill_name,
            "description": meta["description"],
            "parameters": meta["parameters"],
            "test_status": "passed",
            "message": f"Skill '{skill_name}' created successfully. Available as tool 'skill_{skill_name}'."
        }
    
    async def _generate_code(self, description: str, model: str) -> dict:
        """Use LLM to generate skill code."""
        from app.services.skill_validator import ALLOWED_STDLIB, ALLOWED_THIRDPARTY
        
        prompt = SKILL_GEN_PROMPT.format(
            description=description,
            allowed_stdlib=", ".join(sorted(ALLOWED_STDLIB)),
            allowed_thirdparty=", ".join(sorted(ALLOWED_THIRDPARTY))
        )
        
        # Call LLM — adapt this to your existing llm_service.py interface
        # The key is: send the prompt, get back JSON, parse it
        response = await call_llm(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,  # Low temperature for code gen
            max_tokens=4096
        )
        
        # Parse JSON response (handle markdown fencing)
        text = response.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1]  # Remove first line
            text = text.rsplit("```", 1)[0]  # Remove last fence
        
        return json.loads(text)
    
    async def _run_tests(self, skill_dir: Path, timeout: int = 30) -> dict:
        """Run tests in a subprocess with timeout."""
        try:
            proc = await asyncio.create_subprocess_exec(
                "python3", "-m", "pytest", str(skill_dir / "test_skill.py"),
                "-v", "--tb=short", "--no-header",
                cwd=str(skill_dir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={
                    **dict(__import__("os").environ),
                    "PYTHONPATH": str(skill_dir)
                }
            )
            
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout
            )
            
            output = stdout.decode() + stderr.decode()
            passed = proc.returncode == 0
            
            return {"passed": passed, "output": output, "returncode": proc.returncode}
            
        except asyncio.TimeoutError:
            proc.kill()
            return {"passed": False, "output": f"Tests timed out after {timeout}s", "returncode": -1}
        except Exception as e:
            return {"passed": False, "output": str(e), "returncode": -1}
    
    def _get_next_version(self, skill_name: str) -> int:
        """Get the next version number for an existing skill."""
        registry = self._load_registry()
        if skill_name in registry["skills"]:
            return registry["skills"][skill_name].get("version", 1) + 1
        return 1
    
    def _update_registry(self, skill_name: str, meta: dict):
        """Update the registry.json file."""
        registry = self._load_registry()
        registry["skills"][skill_name] = meta
        REGISTRY_FILE.write_text(json.dumps(registry, indent=2, default=str))
    
    def _load_registry(self) -> dict:
        """Load the registry from disk."""
        if REGISTRY_FILE.exists():
            return json.loads(REGISTRY_FILE.read_text())
        return {"skills": {}, "version": 1}
    
    def get_all_skills(self) -> dict:
        """Return all registered skills."""
        return self._load_registry()["skills"]
    
    def delete_skill(self, skill_name: str) -> bool:
        """Delete a skill from disk and registry."""
        skill_dir = GENERATED_SKILLS_DIR / skill_name
        if skill_dir.exists():
            shutil.rmtree(skill_dir)
        
        registry = self._load_registry()
        if skill_name in registry["skills"]:
            del registry["skills"][skill_name]
            REGISTRY_FILE.write_text(json.dumps(registry, indent=2))
            return True
        return False
```

### Step 4: Adapt LLM Call to Your Existing Service

The `_generate_code` method calls `call_llm()`. Adapt this to match your existing LLM service interface in `margot-backend/app/services/llm_service.py`. The key requirements:
- Send a user message with the generation prompt
- Use a cheap model (GPT-4o-mini or similar via OpenRouter)
- Parse the JSON response
- Handle response format variations (markdown fencing, etc.)

Look at how `llm_service.py` currently makes calls (likely via OpenRouter) and match that pattern.

## Files Created

- `margot-backend/generated_skills/` (directory)
- `margot-backend/generated_skills/registry.json` (empty manifest)
- `margot-backend/app/services/skill_generator.py` — Generation pipeline
- `margot-backend/app/services/skill_validator.py` — Static analysis

## Files Modified

- `margot-backend/.gitignore` — Add `generated_skills/*/` exclusion

## Testing

### Unit Tests for Validator

```python
# Test that safe code passes validation
code = '''
import json
from pathlib import Path

async def execute(file_path: str) -> dict:
    """Read a JSON file."""
    try:
        data = json.loads(Path(file_path).read_text())
        return {"success": True, "data": data}
    except Exception as e:
        return {"success": False, "error": str(e)}
'''
result = validate_skill_code(code)
assert result.valid is True

# Test that dangerous code fails
dangerous = '''
import subprocess
async def execute(cmd: str) -> dict:
    result = subprocess.run(cmd, shell=True, capture_output=True)
    return {"success": True, "output": result.stdout.decode()}
'''
result = validate_skill_code(dangerous)
assert result.valid is False
assert "subprocess" in str(result.errors)
```

### Integration Test

Call `SkillGenerator().create_skill("Create a tool that checks if a given URL returns a 200 status code")` and verify:
- A directory appears in `generated_skills/`
- `skill.py` contains valid Python with `async def execute`
- `skill_meta.json` has correct schema
- Tests pass
- Registry is updated

## Rollback

Delete `generated_skills/` directory and the two new service files. No existing functionality is affected.

## Architecture Review Addendum (February 16, 2026)

### Versioning Strategy

When a skill with the same name already exists, the generator should:
1. Increment the version number in `skill_meta.json`
2. Back up the previous version to `generated_skills/<name>/.versions/<version>/` before overwriting
3. Log the version change

The current code handles this partially (`_get_next_version()`), but doesn't preserve the old version. Add:
```python
# Before shutil.rmtree(final_dir):
if final_dir.exists():
    version_dir = final_dir / ".versions" / str(current_version)
    version_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(final_dir, version_dir, dirs_exist_ok=True, 
                     ignore=shutil.ignore_patterns('.versions'))
```

### Deletion Cascade

If a skill is removed while the coordinator has it in `_TOOLS_CACHE` (chat.py), the next tool call for that skill crashes. The `delete_skill()` method must:
1. Remove from disk
2. Remove from `registry.json`
3. Remove from `_TOOLS_CACHE` (the global in chat.py)
4. Invalidate the executor's module cache

Step 3 requires `delete_skill()` to have access to `_TOOLS_CACHE`, or expose a `remove_tool_from_cache(tool_name)` function from chat.py.

### Execution History

Add a lightweight execution log to `skill_meta.json`:
```json
{
    "execution_history": [
        {"timestamp": "...", "success": true, "duration_ms": 142},
        {"timestamp": "...", "success": false, "error": "Timeout"}
    ],
    "total_executions": 47,
    "total_failures": 3,
    "avg_duration_ms": 156
}
```

Cap at last 50 entries. This enables "this skill was called 47 times, failed 3 times" observability.

### Dependency Resolution

Generated skills that import third-party packages (httpx, bs4, etc.) may fail if the package isn't installed. Add a pre-flight check after validation:
```python
# After validate_skill_code() passes, check imports are available:
for node in ast.walk(tree):
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        module_name = node.names[0].name if isinstance(node, ast.Import) else node.module
        root = module_name.split('.')[0]
        if root in ALLOWED_THIRDPARTY:
            try:
                importlib.import_module(root)
            except ImportError:
                return {"success": False, "error": f"Required package '{root}' not installed. Run: pip install {root}"}
```

## Success Criteria

- [ ] Generator produces valid Python skills from natural language descriptions
- [ ] Validator catches dangerous imports and patterns
- [ ] Tests run in sandboxed subprocess with timeout
- [ ] Skills persist to disk and registry
- [ ] Failed generation returns clear error messages
- [ ] Multiple skill creation calls don't corrupt the registry
- [ ] Skill versioning preserves previous versions on overwrite
- [ ] Missing pip dependencies detected before test execution
- [ ] Execution history tracked per skill
