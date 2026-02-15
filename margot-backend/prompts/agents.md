# Prompt Layer (`margot-backend/prompts/`)

Authoritative prompt files used by chat, deep-research, and heartbeat runtime.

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
- **Used by**: main chat coordinator (`app/routers/chat.py`)
- **Load behavior**: loaded once at module import into `SYSTEM_PROMPT`
- **Impact**: governs normal `/api/chat` coordinator behavior
- **Reload note**: requires process reload (or dev `--reload`) to take effect

### `HEARTBEAT.md`
- **Used by**: heartbeat scheduler (`app/services/heartbeat_service.py`)
- **Load behavior**: read from disk each heartbeat run via `_load_checklist()`
- **Impact**: controls proactive checks and what is considered actionable
- **Reload note**: file edits take effect on next heartbeat run; no restart required

### `deep_research_orchestrator.txt`
- **Used by**: Deep Research V2 prompt manager (`PromptManager.get_orchestrator_prompt`)
- **Impact**: angle generation, clarification flow, orchestration rules

### `deep_research_agent.txt`
- **Used by**: Deep Research V2 researchers (`PromptManager.get_researcher_prompt`)
- **Impact**: per-agent research behavior, source handling, report style

### `deep_research_synthesis.txt`
- **Used by**:
  - Deep Research V2 prompt manager (`PromptManager.get_synthesis_prompt`)
  - Synthesis service direct template load (`app/services/deep_research_v2/synthesis_service.py`)
- **Impact**: final report merge and synthesis format

### `writer.txt`
- **Status**: present in prompt set, but not a primary active runtime prompt path in chat router
- **Note**: model is configured in `app/config.py`; keep prompt synced for future/auxiliary use

## Loading Details

- **Chat coordinator prompt path**: `app/routers/chat.py`
  - `COORDINATOR_PROMPT_FILE = prompts/coordinator.txt`
  - `SYSTEM_PROMPT` cached at import time
- **Deep Research prompt paths**: `app/services/deep_research_v2/prompt_manager.py`
  - keys: `coordinator`, `orchestrator`, `researcher`, `synthesis`
  - `PromptManager` caches loaded prompts in memory
- **Heartbeat checklist path**: `app/services/heartbeat_service.py`
  - `HEARTBEAT_CHECKLIST_FILE = prompts/HEARTBEAT.md`

## Important Constraints

- Do not assume prompt variable substitution is automatic.
  - `load_prompt(prompt_name)` returns file contents as-is.
  - Dynamic context is assembled in service code, not prompt file templating.
- Keep prompt files UTF-8 text.
- Prefer additive edits over full rewrites for easier diff review.

## Validation Checklist After Prompt Changes

1. **Coordinator changes**
   - Restart backend (or use `uvicorn --reload`).
   - Run a simple `/api/chat` request and verify tool behavior matches intent.
2. **Heartbeat changes**
   - Run authenticated dry-run: `POST /api/admin/heartbeat/dry-run`.
   - Confirm expected tool calls/status without side effects.
3. **Deep Research changes**
   - Trigger a Deep Research V2 run and verify:
     - angle generation,
     - researcher reports,
     - synthesis output shape.

## Related Code

- `app/routers/chat.py`
- `app/services/heartbeat_service.py`
- `app/services/deep_research_v2/prompt_manager.py`
- `app/services/deep_research_v2/researcher_agent.py`
- `app/services/deep_research_v2/synthesis_service.py`
