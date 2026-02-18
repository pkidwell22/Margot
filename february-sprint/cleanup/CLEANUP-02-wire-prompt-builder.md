# CLEANUP-02: Wire Coordinator Prompt Builder

**Priority**: P0 — Run after CLEANUP-01, before LOBSTER-01  
**Estimated Time**: 2-3 hours  
**Risk**: MEDIUM — changes how the coordinator prompt is loaded (affects every request)  
**Rollback**: Revert `coordinator_prompts.py` and restore `chat.py`'s direct `load_system_prompt()` call

---

## Objective

Replace the current direct-file-load approach with a centralized, composable prompt builder. This gives LOBSTER-01, LOBSTER-06, and LOBSTER-09 clean injection points instead of each ticket independently hacking content into different parts of the message chain.

---

## Current State

### How it works now (`chat.py`):
```python
# Line ~280: Load once at import time
PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"
COORDINATOR_PROMPT_FILE = PROMPTS_DIR / "coordinator.txt"
SYSTEM_PROMPT = load_system_prompt(COORDINATOR_PROMPT_FILE)

# Line ~4382-4387: Used as messages[0] on every request
# System prompt is static, cached by OpenRouter
```

### What exists but is unused (`app/services/coordinator_prompts.py`):
```python
def build_coordinator_system_prompt(base_prompt: str, include_skills: bool = True) -> str:
    sections = [base_prompt]
    if include_skills:
        skills_section = build_skills_section()
        if skills_section:
            sections.append(skills_section)
    return "\n\n".join(sections)
```

This module is **never imported by chat.py**. It has a clean pattern (section-based composition) but only handles Skills V1 context. We're going to expand it.

---

## Step 1: Rewrite `coordinator_prompts.py`

Replace the entire file with a section-registry architecture:

```python
"""
Coordinator System Prompt Builder

Assembles the coordinator's system prompt from composable sections.
Each section is a callable that returns a string (or empty string to skip).
Sections are registered with a priority for ordering.

Used by: chat.py (messages[0] system prompt)
Consumed by: Grok 4.1 Fast coordinator via OpenRouter
"""

import logging
from pathlib import Path
from typing import Callable, Dict, Optional

logger = logging.getLogger(__name__)

# Section registry: name -> (priority, builder_fn)
# Lower priority = earlier in prompt. Base prompt is always priority 0.
_section_registry: Dict[str, tuple[int, Callable[[], str]]] = {}

# Cached base prompt text (loaded from disk once)
_base_prompt: Optional[str] = None
_prompt_file: Optional[Path] = None


def _load_base_prompt() -> str:
    """Load the base coordinator prompt from disk."""
    global _base_prompt, _prompt_file
    if _base_prompt is not None:
        return _base_prompt

    if _prompt_file is None:
        _prompt_file = Path(__file__).parent.parent / ".." / "prompts" / "coordinator.txt"
        _prompt_file = _prompt_file.resolve()

    try:
        _base_prompt = _prompt_file.read_text(encoding="utf-8").strip()
        logger.info(f"Loaded base coordinator prompt ({len(_base_prompt)} chars)")
        return _base_prompt
    except FileNotFoundError:
        logger.error(f"Coordinator prompt not found: {_prompt_file}")
        _base_prompt = "You are Margot, an intelligent AI assistant."
        return _base_prompt


def register_section(name: str, priority: int, builder: Callable[[], str]) -> None:
    """Register a prompt section builder.

    Args:
        name: Unique section identifier (e.g., 'generated_skills', 'alert_context')
        priority: Sort order (lower = earlier). Base prompt is 0. Use:
            10-19 for core capability sections (tiered strategy)
            20-29 for tool/skill metadata sections
            30-39 for runtime context sections (alerts, watches)
        builder: Callable returning section text, or empty string to skip
    """
    if name in _section_registry:
        logger.warning(f"Overwriting prompt section '{name}'")
    _section_registry[name] = (priority, builder)
    logger.info(f"Registered prompt section '{name}' (priority={priority})")


def build_system_prompt() -> str:
    """Assemble the full coordinator system prompt from all registered sections.

    Returns:
        Complete system prompt with base + all active sections joined by double newlines.
    """
    base = _load_base_prompt()
    sections = [base]

    # Sort sections by priority, then build each
    sorted_sections = sorted(_section_registry.items(), key=lambda x: x[1][0])

    for name, (priority, builder) in sorted_sections:
        try:
            content = builder()
            if content and content.strip():
                sections.append(content.strip())
                logger.debug(f"Prompt section '{name}': {len(content)} chars")
        except Exception as e:
            logger.error(f"Prompt section '{name}' failed: {e}")

    prompt = "\n\n".join(sections)
    logger.info(
        f"Built coordinator prompt: {len(prompt)} chars "
        f"({len(sections)} sections: base + {list(_section_registry.keys())})"
    )
    return prompt


def reload_base_prompt() -> str:
    """Force reload of the base prompt from disk. Returns the new prompt text.

    Call this from an admin endpoint or after editing coordinator.txt.
    """
    global _base_prompt
    _base_prompt = None
    return _load_base_prompt()


def get_registered_sections() -> Dict[str, int]:
    """Return registered section names and priorities. For admin/debug use."""
    return {name: priority for name, (priority, _) in _section_registry.items()}
```

---

## Step 2: Wire into `chat.py`

### 2a. Replace the import-time prompt loading

Find and replace the current prompt loading block (around lines 275-310):

**Remove:**
```python
PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"
COORDINATOR_PROMPT_FILE = PROMPTS_DIR / "coordinator.txt"

def load_system_prompt(prompt_file: Path) -> str:
    # ... entire function ...

SYSTEM_PROMPT = load_system_prompt(COORDINATOR_PROMPT_FILE)
logger.info(f"System prompt ready: {len(SYSTEM_PROMPT)} characters")

def get_static_system_prompt() -> str:
    return SYSTEM_PROMPT
```

**Replace with:**
```python
from app.services.coordinator_prompts import build_system_prompt, reload_base_prompt

# Build prompt once at import time (includes base + any registered sections)
SYSTEM_PROMPT = build_system_prompt()
logger.info(f"System prompt ready: {len(SYSTEM_PROMPT)} characters")

def get_static_system_prompt() -> str:
    return SYSTEM_PROMPT
```

### 2b. Preserve OpenRouter prompt caching

**CRITICAL**: The system prompt must remain byte-for-byte identical between requests for OpenRouter's prompt cache to hit. The current architecture achieves this because `SYSTEM_PROMPT` is a module-level constant loaded once.

The new architecture preserves this: `build_system_prompt()` is called once at import time and the result is stored in `SYSTEM_PROMPT`. Section builders that return dynamic content (like LOBSTER-09 alerts) should NOT be registered as prompt sections — they go into `messages[1]` or a pre-query message instead.

**Rule for LOBSTER tickets**:
- **Static sections** (change only on deploy/restart): Register as prompt sections. Examples: tiered strategy (LOBSTER-01), generated skills summary (LOBSTER-06).
- **Dynamic sections** (change per-request): Inject into messages, NOT into the system prompt. Examples: active alerts (LOBSTER-09), watch status.

### 2c. Keep `get_date_context()` unchanged

The date context already lives in `messages[1]` as a separate system message. Don't touch it.

---

## Step 3: Add Admin Reload Endpoint

In `app/routers/admin.py`, add:

```python
from app.services.coordinator_prompts import reload_base_prompt, build_system_prompt, get_registered_sections

@router.post("/reload-prompt", dependencies=[Depends(require_admin_key)])
async def reload_coordinator_prompt():
    """Reload coordinator prompt from disk without restarting the server.

    Use after editing prompts/coordinator.txt.
    Requires X-Admin-Key header (added per CLEANUP-05 guardrail).
    """
    reload_base_prompt()

    # Rebuild the full prompt with all sections
    import app.routers.chat as chat_module
    chat_module.SYSTEM_PROMPT = build_system_prompt()

    return {
        "status": "reloaded",
        "prompt_length": len(chat_module.SYSTEM_PROMPT),
        "sections": get_registered_sections(),
    }


@router.get("/prompt-sections", dependencies=[Depends(require_admin_key)])
async def list_prompt_sections():
    """List all registered prompt sections and their priorities."""
    return {
        "sections": get_registered_sections(),
        "prompt_length": len(build_system_prompt()),
    }
```

---

## Step 4: Register Skills V2 Section (Migration)

If `settings.enable_skills_v2` is True, the Skills V2 context currently gets injected into `messages[1]` via `prepare_skills_for_request()`. This is correct behavior for dynamic per-request content and should NOT move into the prompt builder.

However, the **static skills metadata** (list of available skills and their descriptions) could optionally be registered as a prompt section. This is a judgment call — if the skill list changes rarely, it benefits from prompt caching. If it changes per-request based on query scoring, it stays in messages[1].

**For now**: Leave Skills V2 injection as-is in `messages[1]`. The prompt builder is ready for LOBSTER to add its sections. No need to migrate existing functionality.

---

## Step 5: Remove Stale `execute_coding_task` References

While we're touching the prompt system, clean up the three stale references in `coordinator.txt` that were identified in the LOBSTER-01 fact-check:

Search `prompts/coordinator.txt` for `execute_coding_task` — there should be references around lines ~1101, 1123, 1133 that reference a tool that no longer exists. Remove these lines or replace them with the correct current tool name.

**Verification**: `grep -n "execute_coding_task" prompts/coordinator.txt` — should return zero results after cleanup.

---

## Step 6: Write Tests

Create `tests/test_coordinator_prompts.py`:

```python
"""Tests for coordinator prompt builder."""
import pytest
from app.services.coordinator_prompts import (
    build_system_prompt,
    register_section,
    reload_base_prompt,
    get_registered_sections,
    _section_registry,
)


class TestPromptBuilder:
    def setup_method(self):
        """Clear section registry before each test."""
        _section_registry.clear()

    def test_build_with_no_sections_returns_base(self):
        prompt = build_system_prompt()
        assert len(prompt) > 100  # Base prompt should be substantial
        assert "Margot" in prompt or "assistant" in prompt.lower()

    def test_register_and_build_section(self):
        register_section("test_section", priority=10, builder=lambda: "## Test\nHello world")
        prompt = build_system_prompt()
        assert "## Test" in prompt
        assert "Hello world" in prompt

    def test_empty_section_is_skipped(self):
        register_section("empty", priority=10, builder=lambda: "")
        prompt = build_system_prompt()
        # Should not have extra whitespace from empty section
        assert "\n\n\n\n" not in prompt

    def test_section_ordering_by_priority(self):
        register_section("second", priority=20, builder=lambda: "SECOND_MARKER")
        register_section("first", priority=10, builder=lambda: "FIRST_MARKER")
        prompt = build_system_prompt()
        assert prompt.index("FIRST_MARKER") < prompt.index("SECOND_MARKER")

    def test_failing_section_doesnt_crash(self):
        def bad_builder():
            raise RuntimeError("kaboom")

        register_section("broken", priority=10, builder=bad_builder)
        prompt = build_system_prompt()  # Should not raise
        assert len(prompt) > 100  # Base prompt still present

    def test_reload_base_prompt(self):
        prompt_before = build_system_prompt()
        reload_base_prompt()
        prompt_after = build_system_prompt()
        assert prompt_before == prompt_after  # Same file, same content

    def test_get_registered_sections(self):
        register_section("alpha", priority=5, builder=lambda: "a")
        register_section("beta", priority=15, builder=lambda: "b")
        sections = get_registered_sections()
        assert sections == {"alpha": 5, "beta": 15}
```

---

## Acceptance Criteria (Updated post-CLEANUP-05)

### Guardrails from CLEANUP-05

1. **Admin auth required for reload endpoints**: Both `POST /admin/reload-prompt` and `GET /admin/prompt-sections` MUST use `dependencies=[Depends(require_admin_key)]`. No unauthenticated prompt mutation.

2. **Atomic/locked SYSTEM_PROMPT swap**: `reload_base_prompt()` must atomically replace `chat_module.SYSTEM_PROMPT`. Use a module-level lock or single assignment — never leave `SYSTEM_PROMPT` in a partial state during rebuild (e.g., base loaded but sections not yet appended).

3. **Prompt sections are startup/static unless intentionally rebuilt**: Section builders registered via `register_section()` are called once at import time. Per-request dynamic content (alerts, watch status, skills scoring) goes into `messages[1]` or later, NOT into the cached system prompt. Document this rule in `coordinator_prompts.py` docstring.

### Focused Test Gate

All of the following must pass before merge:

```bash
# Gate tests (must be green)
./venv/bin/python -m pytest tests/test_coordinator_prompts.py tests/test_cleanup05_hardening.py tests/test_chat_integration.py tests/test_coordinator_delegation.py -v

# Import smoke
./venv/bin/python -c "from app.main import app"
```

Pre-existing test failures are documented in `february-sprint/cleanup/KNOWN-TEST-FAILURES.md` and are NOT blockers for this ticket.

### Functional Verification

1. `python -c "from app.services.coordinator_prompts import build_system_prompt; print(len(build_system_prompt()))"` — should print the prompt length
2. `python -c "from app.routers.chat import SYSTEM_PROMPT; print(len(SYSTEM_PROMPT))"` — should print the same length
3. `pytest tests/test_coordinator_prompts.py -v` — all tests pass
4. Start the server and verify:
   - Normal chat requests work (coordinator responds correctly)
   - `POST /api/admin/reload-prompt` returns 200 with section info (requires X-Admin-Key header)
   - `GET /api/admin/prompt-sections` returns the section list (requires X-Admin-Key header)
5. Check OpenRouter logs — system prompt should cache-hit on consecutive requests

---

## Files Modified

- **Rewritten**: `app/services/coordinator_prompts.py` (section-registry architecture)
- **Modified**: `app/routers/chat.py` (import and use prompt builder instead of raw file load)
- **Modified**: `app/routers/admin.py` (add reload + sections endpoints)
- **Modified**: `prompts/coordinator.txt` (remove stale `execute_coding_task` references)
- **Created**: `tests/test_coordinator_prompts.py`

---

## What This Unblocks

After this ticket, LOBSTER tickets inject content by registering sections:

**LOBSTER-01** (tiered strategy):
```python
# In whatever module sets up the tiered strategy
from app.services.coordinator_prompts import register_section

register_section("tiered_strategy", priority=10, builder=lambda: """
<tiered_tool_selection>
When the user asks you to do something, prefer tools in this order:
Tier 1 (Instant): search_web, knowledge tools, Google Cloud tools...
Tier 2 (Shell): Desktop Commander execute_command...
Tier 3 (Browser): browser_control...
</tiered_tool_selection>
""")
```

**LOBSTER-06** (generated skills):
```python
from app.services.coordinator_prompts import register_section

def _build_generated_skills_section() -> str:
    # Query skill registry for active generated skills
    skills = get_active_generated_skills()
    if not skills:
        return ""
    return f"<generated_skills>\n{format_skills(skills)}\n</generated_skills>"

register_section("generated_skills", priority=20, builder=_build_generated_skills_section)
```

**LOBSTER-09** (alerts — dynamic, goes into messages, NOT the prompt builder):
```python
# Alert context is per-request, so it goes into message construction,
# not the static system prompt. This preserves prompt caching.
# See message construction in chat.py around line 4384.
```
