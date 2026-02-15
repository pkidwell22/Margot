# Prompt Layer (`margot-backend/prompts/`)

Authoritative prompt files used by chat, Deep Research V2, and heartbeat runtime.

## Current Directory

```
prompts/
├── coordinator.txt
├── HEARTBEAT.md
├── writer.txt
├── deep_research_agent.txt
├── deep_research_orchestrator.txt
├── deep_research_synthesis.txt
├── agents.md
└── README.md
```

## Runtime Usage Map

### `coordinator.txt`
- **Used by**: main chat coordinator in `app/routers/chat.py`
- **Load behavior**: loaded once at module import into `SYSTEM_PROMPT`
- **Reload note**: requires backend restart (or dev `--reload`) to take effect

### `HEARTBEAT.md`
- **Used by**: heartbeat scheduler in `app/services/heartbeat_service.py`
- **Load behavior**: read from disk each run via `_load_checklist()`
- **Reload note**: edits apply on next heartbeat run, no restart required

### `deep_research_orchestrator.txt`
- **Used by**: Deep Research V2 orchestrator (`PromptManager.get_orchestrator_prompt`)
- **Load behavior**: cached in `PromptManager._cache` after first load

### `deep_research_agent.txt`
- **Used by**: Deep Research V2 researcher agent (`load_prompt("researcher")` in `researcher_agent.py`)
- **Load behavior**: loaded when each researcher agent is initialized

### `deep_research_synthesis.txt`
- **Used by**: Deep Research V2 synthesis service (`_load_prompt_template()` in `synthesis_service.py`)
- **Load behavior**: loaded when `SynthesisService` is instantiated

### `writer.txt`
- **Status**: present in prompt set, not a primary active runtime prompt path in `chat.py`
- **Note**: writer model remains configured in `app/config.py`

## Loading and Caching Details

- **Chat coordinator prompt**:
  - Path: `app/routers/chat.py`
  - `COORDINATOR_PROMPT_FILE = prompts/coordinator.txt`
  - `SYSTEM_PROMPT` is cached at import time

- **Heartbeat checklist**:
  - Path: `app/services/heartbeat_service.py`
  - `HEARTBEAT_CHECKLIST_FILE = prompts/HEARTBEAT.md`
  - Read from disk on each run

- **Deep Research V2 prompt loading**:
  - Path: `app/services/deep_research_v2/prompt_manager.py`
  - `PromptManager` caches orchestrator/coordinator/researcher/synthesis prompts when accessed through its getters
  - Researcher and synthesis runtime paths also load prompt content directly in service code

## Prompt Variables and Templating

- Do not assume global automatic `{variable}` substitution.
- `load_prompt(prompt_name)` returns file contents as-is.
- Dynamic context is applied where explicitly implemented in service code, for example:
  - `researcher_agent.py` uses `.replace(...)` for angle fields
  - `synthesis_service.py` uses `.format(...)` for synthesis context

## Validation Checklist After Prompt Changes

1. **Coordinator changes**
   - Restart backend (or run with `uvicorn --reload`)
   - Run a basic `POST /api/chat/completions` request and verify expected tool behavior
2. **Heartbeat changes**
   - Run authenticated dry-run: `POST /api/admin/heartbeat/dry-run`
   - Confirm status and tool calls are as expected
3. **Deep Research changes**
   - Trigger a Deep Research V2 run and verify:
     - angle generation,
     - researcher reports,
     - final synthesis format

## Related Code

- `app/routers/chat.py`
- `app/services/heartbeat_service.py`
- `app/services/deep_research_v2/prompt_manager.py`
- `app/services/deep_research_v2/researcher_agent.py`
- `app/services/deep_research_v2/synthesis_service.py`

For a longer, architecture-level prompt reference, see `prompts/agents.md`.
