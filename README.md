# Margot

Margot is an AI assistant platform with a FastAPI backend, a React/Tauri desktop client, and a native SwiftUI iOS client. The current product centers on a model-selectable coordinator, chat-scoped internet provider selection, inline reasoning/tool traces, long-running tool workflows, chat history + memory, skills, browser automation, research modes, scheduled tasks, and media generation.

## Repo Layout

```
margot-backend/   FastAPI backend, agents, tools, prompts, DB migrations, workers
margot-ui/        React + TypeScript desktop app (runs in browser or Tauri shell)
IOS-APP/          Native iOS app (SwiftUI)
AGENTS.md         Detailed architecture and runtime reference
```

## Current Product Surface

### Desktop
- Main chat experience with streaming assistant responses
- Unified inline reasoning + tool trace previews that stay visible during active workflows
- Skill-first slash menu (`/`) and queued `Use In Chat` skill flow
- Skills Library + Injection Debugger
- Coordinator model picker with app-scoped persistence and backend-curated model catalog
- Chat-scoped internet provider picker (`Firecrawl` or `Brave Search`) next to model selection
- Chat library grouped by recency (`Pinned`, `Today`, `Last 7 Days`, month buckets)
- Assistant message footer now shows relative timestamp plus the responding model label
- `Code` tab currently reuses the chat surface, while keeping `Review` and `Project files` side panes visible
- Scheduled Tasks and Configuration pages

### iOS
- Native chat with SSE streaming and attachments
- Slash skill queueing, Skills Library, Skill Detail, and Injection Debugger
- Tool trace + reasoning trace support for standard sessions
- Coordinator model selection in Advanced Settings using the same curated backend catalog
- Scheduled Tasks and Settings surfaces
- Conversation sidebar grouped by recency with search

### Backend
- Model-agnostic coordinator runtime via OpenRouter with profile/capability resolution
- Current default certified coordinator: `x-ai/grok-4.1-fast`
- Current interactive coordinator resilience: pre-first-real-chunk failure classification, conservative retry/fallback, and provider model verification logs
- Search-provider routing for chat-scoped internet provider selection:
  - `firecrawl` for search + fetch parity
  - `brave` for lower-cost `web_search` in standard chat
  - `web_fetch`, Light Research V2, and Deep Research V2 remain Firecrawl-backed in v1
- Four-layer memory system (short-term, semantic, episodic, procedural)
- Browser agent / browser lite tooling, Google Cloud, GitHub, file ops, search, Gmail, Drive, Sheets, Calendar, PageSpeed, TTS, image generation, video generation
- Scheduled task executor with continuation slices, cancellation, and verification guardrails
- Skills system with library/debug routes and optional generated-skill runtime

## Coordinator Model Selection

- Interactive chat now supports backend-curated coordinator model selection across desktop and iOS.
- The backend exposes `/api/models/coordinator` and `/api/models/coordinator/{model_id}` as the source of truth for selectable models, tiers, warnings, and badges.
- The coordinator runtime resolves the selected model through `ModelProfile` + `ModelCatalog` and executes through a normalized OpenRouter adapter.
- The current catalog includes certified, fallback-assisted, and experimental tiers; scheduled tasks intentionally remain pinned to the default certified Grok path.
- The interactive coordinator also includes a conservative resilience layer: pre-first-chunk failure classification, one retry for clearly transient failures, and fallback to the default certified coordinator for selected retryable model-attributable failures.

## Core Modes

| Mode | Purpose |
|---|---|
| Standard chat | Fast general assistant with tools |
| Light Research V2 | Faster structured research pass |
| Deep Research V2 | Multi-agent premium research |
| Browser Control | Agentic browser automation |
| Nano Banana | Image generation / edit / blend |
| Veo 3.1 | Video generation |

## Quick Start

### Backend

```bash
cd margot-backend
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
python run_dev.py
```

### Desktop UI

```bash
cd margot-ui
npm install
npm run dev
```

### Desktop Tauri Shell

```bash
cd margot-ui
npm run tauri dev
```

### iOS

Open `IOS-APP/Margot.xcodeproj` in Xcode and run the `Margot` scheme.

## Minimum Environment

Start from `margot-backend/.env.example` and set at least:

```bash
OPENROUTER_API_KEY=...
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=margot
POSTGRES_USER=margot
POSTGRES_PASSWORD=...
```

Common optional integrations:
- `OPENAI_API_KEY` - embeddings
- `FIRECRAWL_API_KEY` - web search / scraping
- `BRAVE_SEARCH_API_KEY` - Brave Search web discovery
- `BRAVE_SEARCH_ENABLED=true` - enable Brave search routing
- `GOOGLE_AI_STUDIO_API_KEY` - image + video generation
- `ELEVENLABS_API_KEY` - TTS
- `GITHUB_TOKEN` - GitHub tooling

Feature flags worth knowing:
- `TASK_EXECUTOR_ENABLED=false`
- `WORKER_MODE=off`
- `ENABLE_SKILLS_V2=false`
- `ENABLE_GENERATED_SKILLS=false`
- `COORDINATOR_FALLBACK_ENABLED=true`

## Important API Routes

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/api/health` | Health check |
| `POST` | `/api/chat/stream` | Main streaming chat endpoint |
| `POST` | `/api/chat/completions` | Main chat endpoint |
| `GET` | `/api/models/coordinator` | Curated coordinator model catalog |
| `GET` | `/api/models/coordinator/{model_id}` | Coordinator model detail |
| `GET` | `/api/conversations` | Conversation list |
| `GET` | `/api/conversations/{id}` | Conversation detail |
| `GET` | `/api/chat/conversations` | Legacy compatibility route |
| `POST` | `/api/files/upload` | File uploads |
| `GET` | `/api/skills` | Skill list |
| `GET` | `/api/skills/{skill_name}` | Skill detail |
| `POST` | `/api/skills/debug-partition` | Injection debugger backend |
| `GET` | `/api/scheduled-tasks` | List scheduled tasks |
| `POST` | `/api/scheduled-tasks` | Create scheduled task |
| `POST` | `/api/images/generate` | Image generation |
| `POST` | `/api/deep-research-v2/start` | Deep research |

## Notes

- Scheduled tasks are the canonical proactive automation path. The legacy heartbeat/watch subsystem is retired.
- Google Cloud tooling runs through the backend-local runtime; a separate Cloud Run MCP service is not required by the current code path.
- The old Freya coding subagent is not part of the active runtime anymore.

## More Documentation

- `AGENTS.md` - architecture, runtime, tools, and historical notes
- `Ide-of-March-sprint/agnostic-coordinator/` - planning and rollout docs for the model-agnostic coordinator work

## License

Private project. All rights reserved.
