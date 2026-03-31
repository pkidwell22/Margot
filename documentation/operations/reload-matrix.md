# Reload Matrix

What kind of reload is required when you change something. Each row answers:
"I changed X — what do I need to do for the change to take effect?"

## Backend Subsystems

| What changed | Source files | Cache mechanism | How to reload | Restart required? |
|---|---|---|---|---|
| **Coordinator prompt** (`prompts/coordinator.txt`) | `coordinator_prompts.py` | Lazy-loaded global `_base_prompt`; cached until cleared | `POST /api/admin/reload-prompt` (atomic swap via `_reload_lock`) | No — endpoint clears cache and swaps `chat.SYSTEM_PROMPT` in-place |
| **Prompt section registrations** (e.g., generated-skills summary) | `coordinator_prompts.py` `register_section()` | `_section_registry` dict; populated at import time by each module | Restart | Yes — sections register during module import; no runtime re-registration path |
| **Deep Research prompts** (`prompts/deep_research_*.txt`) | `deep_research_v2/prompt_manager.py` | `PromptManager._cache` class-level dict; populated on first use per key | `PromptManager.clear_cache()` (no HTTP endpoint exposed) | Practically yes — no external trigger; call `clear_cache()` via shell or restart |
| **Skills** (`skills/*/SKILL.md`) | `skills_manager.py` | `SkillsManager` singleton; discovered at first `get_skills_manager()` call | `POST /api/skills/refresh` — calls `refresh_skills()` which re-discovers | No |
| **Generated skills** (`generated_skills/`) | `skill_registry.py` | Reads `registry.json` from disk on every call (`_load_registry()`) — no long-lived cache | `invalidate(name)` clears executor cache for one skill | No — registry reads are uncached; executor module cache cleared via `invalidate()` |
| **Skill inventory** (unified canonical inventory) | `skill_inventory.py` | Module-level `_canonical_inventory` list | `refresh_canonical_inventory()` — called from skills refresh when unified runtime enabled | No — piggybacked on `POST /api/skills/refresh` |
| **Task executor prompt** | `task_executor.py` lines 1553-1664 | Calls `build_system_prompt()` fresh each slice execution — not cached across slices | N/A — rebuilds each slice from `coordinator_prompts` | No for prompt text (reads live); Yes if prompt *section registration* changed |
| **Task executor runtime skill prompt** (`prompts/scheduled_task_runtime_skill.md`) | `task_executor.py` `_build_scheduled_task_runtime_skill()` | Read from disk each slice execution | N/A — reads live | No |
| **Google Cloud runtime** | `google_cloud/runtime_selector.py` | Singleton `_runtime_instance`; created on first `get_google_runtime()` | `reset_runtime()` exists but no HTTP endpoint | Restart (or call `reset_runtime()` manually) |
| **Google OAuth connections** | `google_cloud/oauth_service.py`, DB | Tokens stored in DB; runtime fetches fresh tokens per-request | `POST /connections/{id}/oauth/refresh` refreshes one connection | No — tokens come from DB, not memory cache |
| **MCP clients** (Desktop Commander, GitHub) | `mcp/desktop_commander_client.py`, `mcp/github_client.py` | Singletons; initialized in `lifespan` or lazily on first use | Restart | Yes — MCP subprocess connections are long-lived |
| **Tool schemas cache** | `chat_tools.py` `initialize_tools_cache()` | Module-level `_TOOLS_CACHE`; built at startup from all tool sources | Restart | Yes — no refresh endpoint |
| **App settings** (`.env`, `config.py`) | `app/config.py` via pydantic-settings | Read at import time; `settings` is a frozen singleton | Restart | Yes — pydantic-settings reads `.env` once at import |
| **Database schema** (Alembic migrations) | `alembic/versions/` | N/A — applied to PostgreSQL | `alembic upgrade head` then restart | Yes — restart to pick up new ORM assumptions |
| **Python code** (`app/**/*.py`) | Any module | Python module cache | Automatic (uvicorn `--reload` watches `app/` `.py` files) | Auto-restart via file watcher in dev; manual restart in prod |

## Frontend

| What changed | Source files | Cache mechanism | How to reload | Restart required? |
|---|---|---|---|---|
| **TypeScript/React code** (`margot-ui/src/`) | Any `.ts`/`.tsx` | Vite HMR | Automatic — Vite hot-reloads on save | No |
| **Environment variables** (`VITE_*`) | `.env` or `.env.local` | Baked into bundle at build time via `import.meta.env` | Restart Vite dev server | Yes — env vars are compile-time constants |
| **API URL** | `src/config/api.ts` | `VITE_API_URL` env var, defaults to `http://127.0.0.1:8000` | Restart Vite dev server if env changed; HMR if code changed | Only if env var changed |
| **Tauri config** (`tauri.conf.json`) | `src-tauri/tauri.conf.json` | Read at Tauri build/dev start | Restart `npm run tauri dev` | Yes |

## Dev Server File Watcher

The backend dev server (`run_dev.py`) uses uvicorn's `--reload` with:

- **Watches**: `app/` directory only, `*.py` files only
- **Excludes**: `venv/`, `tests/`, `scripts/`, `alembic/`, `__pycache__/`, `.git/`, `node_modules/`, plus runtime artifact dirs (`generated_skills/`, `browser_traces/`, `terminal_logs/`, `data/recording_sessions/`, etc.)

**What this means in practice**:
- Editing files under `app/` auto-restarts the backend
- Editing `prompts/*.txt` does NOT auto-restart — use `POST /api/admin/reload-prompt` for coordinator prompt
- Editing `skills/*/SKILL.md` does NOT auto-restart — use `POST /api/skills/refresh`
- Editing `run_dev.py` itself does NOT auto-restart — manual restart required
- Editing files outside `app/` (e.g., `alembic/`, `scripts/`, root config) does NOT auto-restart

## Quick Reference

| I changed... | Do this |
|---|---|
| Python code in `app/` | Nothing — auto-reloads in dev |
| `prompts/coordinator.txt` | `POST /api/admin/reload-prompt` |
| `prompts/deep_research_*.txt` | Restart backend |
| A skill's `SKILL.md` | `POST /api/skills/refresh` |
| `.env` | Restart backend |
| Frontend `.ts`/`.tsx` | Nothing — Vite HMR |
| Frontend `VITE_*` env | Restart Vite |
| Alembic migration | `alembic upgrade head` then restart backend |
| Google OAuth expired | `POST /connections/{id}/oauth/refresh` or re-run OAuth flow |
| Tauri config | Restart `npm run tauri dev` |
