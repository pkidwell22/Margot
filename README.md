# Margot

Margot is an AI assistant platform with three active clients:

- `margot-backend/` - FastAPI backend, tool/runtime orchestration, workers, prompts, migrations, tests
- `margot-ui/` - React + TypeScript desktop/web client (also runs inside Tauri)
- `IOS-APP/` - Native SwiftUI iOS client

The current product centers on a model-selectable coordinator, chat-scoped internet provider selection, inline reasoning/tool traces, context laundering for large tool payloads, browser automation, research modes, scheduled tasks, skills, media generation, and multi-connection Google Cloud tooling.

Google Docs is now a first-class native workflow in the backend: Margot can compose structured report docs, update existing sections with section-aware tools, insert native tables/images, and run post-edit QA verification.

## Current Product Surface

### Desktop (`margot-ui/`)

- Streaming chat with inline reasoning + tool trace surfaces
- Trace UI now supports optimistic next-step placeholders, animated step/tool reveal, and tighter assistant-column alignment during streaming
- Coordinator model picker backed by the backend model catalog
- Chat-scoped internet provider picker (`brave` or `firecrawl`)
- Skill-first slash menu, Skills Library, and injection/debug tooling
- Chat history grouped by recency (`Pinned`, `Today`, `Last 7 Days`, month buckets)
- Scheduled Tasks page and configuration/admin-facing surfaces
- Image/video/chat rendering for markdown, traces, uploads, and Vega-Lite content

### iOS (`IOS-APP/`)

- Native SwiftUI chat with SSE streaming, attachments, and grouped conversation history
- Tool trace summary/feed for standard chat sessions
- Skills Library, slash-skill queueing, and injection/debug surfaces
- Coordinator model selection and default internet-provider persistence
- Scheduled Tasks UI and advanced settings for reasoning/media/browser toggles

### Backend (`margot-backend/`)

- Model-agnostic OpenRouter coordinator with curated model catalog and runtime capability resolution
- Default certified coordinator: `x-ai/grok-4.1-fast`
- Interactive chat resilience: pre-first-real-chunk failure classification, retry, and fallback handling
- Provider reasoning is sanitized before trace emission and reinjection so empty/invalid reasoning blocks do not break frontier-model tool loops
- Chat-scoped internet provider routing:
  - `brave` for lower-cost `web_search`
  - `firecrawl` for search/fetch parity, `web_fetch`, and research runtimes
- Context laundering service for tool outputs before LLM reinjection
- Docs/Slides/Sheets outputs now bypass laundering and stay exact for structure-aware mutation workflows
- Memory system (short-term, semantic, episodic, procedural)
- Browser automation, Google Cloud, GitHub, file ops, search, media generation, skills, and scheduled tasks
- Google Docs-native report system: `docs_compose_report`, section-aware update tools, native tables/images, and `docs_qa_check`

## Architecture Highlights

### Coordinator Runtime

- Interactive chat resolves `request.model` through `ModelCatalog` and `ModelProfile`
- `OpenRouterChatAdapter` normalizes streaming and non-streaming completions
- Certified coordinator models in `margot-backend/app/services/models/profiles.py`:
  - `x-ai/grok-4.1-fast`
  - `anthropic/claude-sonnet-4.6`
  - `google/gemini-3.1-pro-preview-customtools`
- Fallback models include `openai/gpt-5.4`, `z-ai/glm-5`, `minimax/minimax-m2.5`, `minimax/minimax-m2.7`, `moonshotai/kimi-k2.5`, `xiaomi/mimo-v2-pro`, and `xiaomi/mimo-v2-omni`

### Context Laundering

- Large tool payloads are processed by `margot-backend/app/services/context_launderer.py` before being appended back into LLM context
- Integrated across:
  - streaming chat
  - non-streaming chat
  - scheduled task executor
  - legacy deep research
  - Deep Research V2
- Modes currently used: `raw`, `summary`, `truncated`, `already_processed`
- Search-heavy coordinator turns now distinguish summarization strategy, including deterministic `structured_search_extract` for `search_web` results versus helper-model `llm_summary`
- Helper-model contract uses `settings.fast_model` (default `openai/gpt-4o-mini`)
- Admin visibility: `GET /api/admin/launderer-stats`

### Research Tiers

| Mode | Purpose |
|---|---|
| Standard chat | Fast general assistant with tools |
| Light Research | Faster subtopic-based research pipeline |
| Deep Research V2 | 4-agent premium research with cross-pollination |

Deep Research V2 keeps a dedicated worker-compression path for search-heavy results and marks those payloads as already processed so they are not re-summarized by the shared launderer.

### Scheduled Tasks

- Scheduled tasks are the canonical proactive automation surface
- Legacy heartbeat/watch runtime is retired
- Executor supports continuations, cooperative cancellation, verification guardrails, and runtime skill injection
- Scheduled tasks intentionally remain pinned to the default certified Grok coordinator path rather than user-selected chat models

### Google Workspace and Docs

- Google Cloud tooling runs in a backend-local multi-connection runtime; a separate Cloud Run MCP service is not required by the active path
- Marketing-style tools (GA4 / GSC / GMC / PageSpeed) route through the marketing connection family; Gmail / Drive / Docs / Slides / Sheets / Calendar route through productivity
- Preferred Docs report path is now native composition rather than markdown cleanup:
  - `docs_compose_report` for structured report creation
  - `docs_append_to_section`, `docs_replace_section_by_heading`, `docs_insert_section_after_heading` for report updates
  - `docs_qa_check` for post-create/post-edit verification
  - `docs_create_document` + `docs_format_markdown` remain as fallback for raw markdown/text import workflows

## Repo Layout

```text
margot-backend/   FastAPI backend, agents, tools, prompts, DB migrations, workers
margot-ui/        React + TypeScript desktop/web client
IOS-APP/          Native SwiftUI iOS client
AGENTS.md         Current architecture and runtime reference
```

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

### Tauri Shell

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
- `FIRECRAWL_API_KEY` - Firecrawl-backed web search/scraping
- `BRAVE_SEARCH_API_KEY` - Brave Search discovery
- `BRAVE_SEARCH_ENABLED=true` - enable Brave provider routing
- `GOOGLE_AI_STUDIO_API_KEY` - image + video generation
- `ELEVENLABS_API_KEY` - TTS
- `GITHUB_TOKEN` - GitHub tooling

Notable feature flags/config toggles:

- `COORDINATOR_FALLBACK_ENABLED=true`
- `ENABLE_SKILLS_V2=false`
- `ENABLE_GENERATED_SKILLS=false`
- `TASK_EXECUTOR_ENABLED=false`
- `CONTEXT_LAUNDERER_ENABLED=true`
- `CONTEXT_LAUNDERER_COORDINATOR_ENABLED=true`
- `CONTEXT_LAUNDERER_TASK_EXECUTOR_ENABLED=true`
- `CONTEXT_LAUNDERER_RESEARCH_ENABLED=true`

## Important Routes

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/api/health` | Health check |
| `POST` | `/api/chat/stream` | Main streaming chat |
| `POST` | `/api/chat/completions` | Main non-streaming chat |
| `GET` | `/api/models/coordinator` | Coordinator model catalog |
| `GET` | `/api/models/coordinator/{model_id}` | Coordinator model detail |
| `GET` | `/api/conversations` | Conversation list |
| `GET` | `/api/conversations/{id}` | Conversation detail |

| `POST` | `/api/files/upload` | File upload |
| `GET` | `/api/skills` | Skill list |
| `POST` | `/api/scheduled-tasks` | Create scheduled task |
| `GET` | `/api/admin/launderer-stats` | Context laundering metrics |
| `POST` | `/api/images/generate` | Image generation |
| `POST` | `/api/deep-research-v2/start` | Deep Research V2 |

## Current Notes

- Google Cloud tooling runs from a backend-local runtime; a separate Cloud Run MCP service is not required by the active code path.
- Normal coordinator sessions now prefer non-browser tools for ordinary web reading/research; browser control is reserved for explicit browser tasks or workflows that truly require rendered-page interaction.
- The old Freya coding subagent is not part of the active runtime.
- Tool-result shaping uses `context_launderer.py` as the single canonical path.
- Trace observability now records both `processing_mode` and `processing_strategy` for laundered tool results.
- `token_count` still exists in conversation schema/service responses, but it is not an active surfaced UI feature.

## More Documentation

- `agents.md` - current architecture, runtime surfaces, and active subsystem notes
- `documentation/README.md` - documentation index and system-of-record entry
- `documentation/cleanup/00-OVERVIEW.md` - cleanup program overview and ticket map
- `Ide-of-March-sprint/` - historical branch planning notes, not the canonical doc tree

## License

MIT + NO CLAUDE License (MITNC-1.0) — see `LICENSE.md`.
