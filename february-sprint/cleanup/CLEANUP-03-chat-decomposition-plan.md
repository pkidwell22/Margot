# CLEANUP-03: chat.py Decomposition Plan

**Priority**: P1 — Design document. Execute post-LOBSTER.  
**Estimated Time**: Design only (this ticket). Implementation: 1-2 days.  
**Risk**: HIGH if done during LOBSTER sprint (merge conflicts with every ticket). LOW if done after.  
**Blocks**: Nothing. This is a blueprint for future refactoring.

---

## Problem

`app/routers/chat.py` is 198KB / ~5,000 lines. It contains:

1. **Tool schema registry** — `initialize_tools_cache()`, `_TOOLS_CACHE`, `get_tools_for_query()` (~250 lines)
2. **Tool dispatch** — `execute_tool_call()` with 30+ elif branches (~900 lines)
3. **Display name mapping** — `TOOL_DISPLAY_NAMES` dict (~100 lines)
4. **ReAct loop** — `stream_with_tool_calling()` including streaming, context pruning, iteration control (~500 lines)
5. **Message construction** — system prompt assembly, memory injection, skills context, date context (~300 lines)
6. **Request routing** — `create_completion()` with bypass flags for Nano Banana, Sora, Veo, Freya, research modes (~200 lines)
7. **Skills V2 request handling** — `prepare_skills_for_request()`, `handle_read_skill()`, `ChatRequestContext` (~200 lines)
8. **Fast-path handlers** — recording commands, PageSpeed workflow (~200 lines)
9. **Helper functions** — `debug_print()`, `summarize_tool_arguments()`, streaming utilities (~200 lines)
10. **Pydantic models** — `ChatRequest`, response models (~100 lines)

Every LOBSTER ticket adds to this file. Without decomposition, it will approach 7,000+ lines by sprint end.

---

## Proposed Extraction Plan

### Module 1: `app/services/tool_registry.py`

**Extract from chat.py:**
- `_TOOLS_CACHE` global
- `_TOOLS_CACHE_LOADED` flag
- `initialize_tools_cache()` (lines ~627-870)
- `get_tools_for_query()` (lines ~895-946)
- `TOOL_DISPLAY_NAMES` dict (lines ~386-600)
- `get_tool_semaphore()` and `MAX_CONCURRENT_TOOLS`

**Interface:**
```python
async def initialize() -> None:
    """Called once at startup from main.py lifespan."""

def get_tools(user_query: str = None, conversation_history: list = None) -> tuple[list, str]:
    """Returns (tool_schemas, tool_choice). Replaces get_tools_for_query()."""

def get_display_name(tool_name: str) -> str:
    """Map internal tool name to user-facing label."""

def register_tools(tool_schemas: list[dict]) -> None:
    """Hot-register new tools (used by LOBSTER-05 skill executor)."""

def get_semaphore() -> asyncio.Semaphore:
    """Concurrency limiter for parallel tool execution."""
```

**Why this helps LOBSTER**: LOBSTER-02 (browser-lite), LOBSTER-05 (skill hot-registration), and LOBSTER-09 (watch CRUD tools) all need to add tools to the cache. With a dedicated module, they import `register_tools()` instead of reaching into chat.py internals.

---

### Module 2: `app/services/tool_dispatch.py`

**Extract from chat.py:**
- `execute_tool_call()` (lines ~1414-1900) — the entire elif chain

**Interface:**
```python
async def dispatch(
    tool_name: str,
    tool_arguments: dict,
    *,
    user_id: str = None,
    connection_id: str = None,
    conversation_id: str = None,
    request_context: ChatRequestContext = None,
) -> str:
    """Route a tool call to its handler. Returns result string."""
```

**Internal structure**: Instead of a giant elif chain, use a dispatch registry:
```python
# Each handler module registers itself
_dispatch_table: Dict[str, Callable] = {}

def register_handler(prefix_or_name: str, handler: Callable) -> None:
    """Register a tool dispatch handler."""
    _dispatch_table[prefix_or_name] = handler

async def dispatch(tool_name: str, tool_arguments: dict, **ctx) -> str:
    # Check exact name match first, then prefix match
    handler = _dispatch_table.get(tool_name)
    if not handler:
        for prefix, h in _dispatch_table.items():
            if tool_name.startswith(prefix):
                handler = h
                break
    if handler:
        return await handler(tool_name, tool_arguments, **ctx)
    raise UnknownToolError(tool_name)
```

**Why this helps LOBSTER**: LOBSTER-02 adds browser-lite handlers, LOBSTER-05 adds skill execution, LOBSTER-09 adds watch CRUD. Each registers its handlers in its own module instead of adding elif branches to a 900-line function.

---

### Module 3: `app/services/message_builder.py`

**Extract from chat.py:**
- `get_date_context()` 
- `get_static_system_prompt()`
- The message construction logic from `create_completion()` (lines ~4136-4387)
- Memory injection logic
- Skills context injection logic

**Interface:**
```python
@dataclass
class MessageContext:
    user_query: str
    conversation_history: list[dict]
    user_id: Optional[str] = None
    enable_memory: bool = True
    skill_context: str = ""
    alert_context: str = ""  # LOBSTER-09

async def build_messages(ctx: MessageContext) -> list[dict]:
    """Assemble the full message array for the coordinator.

    Returns:
        messages[0]: Static system prompt (cached by OpenRouter)
        messages[1]: Semi-static context (date + memory + skills)
        messages[2..N-1]: Conversation history
        messages[N]: User query (+ any pre-query injections like alerts)
    """
```

**Why this helps LOBSTER**: LOBSTER-09 needs to inject alert context before the user query. LOBSTER-06 needs to inject generated skills metadata. With a dedicated builder, each ticket adds to a clean data structure instead of inserting lines into a 300-line block buried in chat.py.

---

### What Stays in chat.py

After extraction, chat.py becomes a thin router (~500-800 lines):

```python
# chat.py — Coordinator request router

from app.services.tool_registry import initialize as init_tools, get_tools
from app.services.tool_dispatch import dispatch as dispatch_tool
from app.services.message_builder import build_messages, MessageContext
from app.services.coordinator_prompts import build_system_prompt

# Request routing (create_completion)
# ReAct loop (stream_with_tool_calling) — stays here, it's the core orchestration
# Streaming logic — stays here, tightly coupled to SSE transport
# Fast-path handlers — could extract later but low priority
```

The ReAct loop stays because it's the core orchestration logic and is tightly coupled to the streaming/SSE transport. Extracting it would require passing too many callbacks and lose clarity.

---

## Implementation Order

If/when this is executed post-LOBSTER:

1. **Extract tool_registry.py first** — smallest surface area, most LOBSTER tickets benefit
2. **Extract tool_dispatch.py second** — biggest line reduction, converts elif chain to registry
3. **Extract message_builder.py third** — most complex due to memory/skills integration

Each extraction should be its own PR with:
- The new module with full type hints
- Updated imports in chat.py
- A test file proving the extracted module works identically
- `grep` verification that no other file was importing the old location

---

## Risk Mitigation

**Do NOT attempt this during the LOBSTER sprint.** Every LOBSTER ticket modifies chat.py. Extracting modules while 13 tickets are adding code to the same file guarantees merge conflicts and regressions.

**Best timing**: After LOBSTER ships and stabilizes. Budget 1-2 days. Each module extraction is independently deployable — you don't have to do all three at once.

---

## Relationship to CLEANUP-02

CLEANUP-02 (prompt builder wiring) is a small, safe version of the message_builder extraction. It pulls out just the system prompt composition and can be done now because it touches a single assignment line in chat.py, not the entire message construction flow.

The full message_builder extraction (Module 3 above) would subsume what CLEANUP-02 does, but CLEANUP-02 is worth doing now because LOBSTER needs it immediately.
