# Margot

Margot is a multi-agent AI desktop assistant with a Mem0-inspired four-layer memory system, 140+ tools spanning Google Cloud, GitHub, file operations, and specialized services, and a Coordinator agent (Grok 4.1 Fast, 2M token context) that orchestrates everything through a ReAct reasoning loop. Clients include a React/Tauri desktop app and a native iOS app.

## Repository Map

```
margot-backend/          FastAPI backend — agents, tools, memory, prompts, DB migrations
margot-ui/               React + TypeScript desktop UI (Tauri shell)
IOS-APP/                 Native iOS client (SwiftUI, iOS 17+)
agents.md                Full architecture reference (living document)
```

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Coordinator Agent                         │
│          (Grok 4.1 Fast via OpenRouter)                      │
│                                                              │
│  • ReAct loop orchestration (max 30 iterations)              │
│  • Tool routing and execution                                │
│  • Context assembly from memory layers                       │
│  • Enhanced reasoning (2M token context)                     │
└──────────────────┬──────────────────────────────────────────┘
                   │
       ┌───────────┼───────────────────────────────────┐
       │           │                                   │
┌──────▼─────┐ ┌───▼────────────┐ ┌────────────────────▼─────┐
│  Memory    │ │ Tool Services  │ │  Specialized Subagents   │
│  Manager   │ │                │ │                          │
│            │ │ • Web Search   │ │  • Nano Banana (Images)  │
│ • Short    │ │ • File Ops     │ │  • Veo 3.1 (Video)       │
│ • Semantic │ │ • GitHub       │ │  • Generated Skills      │
│ • Episodic │ │ • Google Cloud │ │  • Browser Agent (Web)   │
│ • Procedur │ │ • Voice TTS    │ │  • Light Research V2     │
└────────────┘ └────────────────┘ └──────────────────────────┘
```

## Recent Updates (2026-03-09)

- **Skill standardization shipped**: the desktop app now has a structured skills library, archetype-first creation flow, form-based editing with raw-source fallback, and a shared frontmatter/source serializer.
- **Chat skill injection is now explicit**: skills can be queued with `Use In Chat`, shown as next-message chips in the composer, and selected from the `/` menu.
- **Slash menu is now skill-first**: typing `/` shows the full skill inventory grouped by category; all current backend skills expose `slash_commands`, and built-in toggles remain on the chat input buttons instead of duplicating inside the slash menu.
- **Runtime skill injection expanded**: backend skill selection now supports phrase-based force injection, slash-alias injection, manual UI injection reasons, and desktop debug partition inspection.

## Recent Updates (2026-03-06)

- **Heartbeat/watch feature retired**: the legacy heartbeat/watch subsystem has been removed from backend runtime, admin endpoints, coordinator tool injection, config UI, and tests; scheduled tasks are now the canonical path for proactive automation.
- **Compatibility preserved during removal**: deprecated `HEARTBEAT_*` config fields remain as backend no-op compatibility settings so older local `.env` files do not break startup.
- **Executor lease heartbeat remains internal-only**: the scheduled-task worker still uses its own lease heartbeat for stale-run recovery and cooperative cancellation; only the user-facing heartbeat/watch subsystem was removed.
- **Scheduled email formatting hardened**: scheduled Gmail sends now normalize escaped newline-heavy bodies, coerce markdown-dominant hybrid HTML/markdown content down the markdown formatting path, and generate UTF-8 multipart email output with plain-text fallback for HTML.
- **Desktop configuration cleaned up**: the retired Heartbeat + Watches config section was removed, `ADMIN_API_KEY` was retained under Server settings, and config rows were visually simplified into solid lighter-gray blocks.

## Recent Updates (2026-03-04)

- **Google Cloud runtime clarified**: repository default path is backend-local Google tool execution (`margot-backend/app/mcp/google_cloud_client.py` -> `margot-backend/app/mcp/google_cloud_mcp_server.py`) with server-side OAuth; no remote Cloud Run MCP endpoint is required by code.
- **Cloud Run decommission planning added**: migration tickets documented under `Ide-of-March-sprint/death-of-cloud-run/` (`DCR-001` to `DCR-006`) for runtime abstraction, credential/fallback hardening, full tool-family migration, and controlled Cloud Run decommissioning.
- **Configuration workspace + Gmail reconnect controls shipped**: desktop Configuration now has section pinning/selection, per-section draft save/clear behavior, and slot-driven Gmail reconnect actions.
- **OAuth reconnect hardening completed**: slot-aware reconnect/cancel flow is live (`work` -> marketing OAuth path, `personal` -> productivity OAuth path) with stale-flow cancellation, stale-connection purge, and replace-existing-email handling.
- **iOS attachment surface redesign completed**: chat input/attachment UI now uses solid-color styling (no translucency), and the Add Files sheet was redesigned to match the desktop/site visual language.

## Recent Updates (2026-03-02)

- **Legacy conversation API compatibility restored**: `/api/chat/conversations`, `/api/chat/conversations/{conversation_id}`, and `DELETE /api/chat/conversations/{conversation_id}` are available again for older clients; canonical conversation APIs remain under `/api/conversations`.
- **Deep Research V2 state-store hardening**: orchestrator/session/buffer lifecycle now uses async store abstractions end-to-end (no direct in-memory dict access in orchestrator internals).
- **Deep Research synthesis test alignment**: integration test now mocks `stream_completion` to match the current streaming synthesis implementation.
- **Frontend logging + hygiene sweep complete**: direct `console.*` usage was migrated to `src/utils/logger.ts` across remaining hooks/components/services.
- **Verification baseline updated**: targeted backend suite passes (`41 passed`), `npm run lint` is clean, and `npm run build` succeeds.

## Recent Updates (2026-03-01)

- **Scheduled-task skill injection parity**: when Skills V2 is enabled (`enable_skills_v2=true`), scheduled executor injects selected skills context and supports `read_skill` execution in scheduled loops.
- **Runtime skill prompt is now file-based**: scheduled runtime behavior loads from editable markdown at `margot-backend/prompts/scheduled_task_runtime_skill.md` (with fallback if missing).
- **Global mutation verification hardening**: scheduled runs now fail if required writes are missing, writes are unverified, or output self-reports `VERIFIED: false`.
- **Non-destructive default enforcement**: preserve/append/upsert tasks now fail on suspicious truncation/overwrite unless prompt explicitly requests replacement.
- **Google Cloud workflow guidance improved**: runtime skill now explicitly documents artifact-first mode (`/tmp/...json`) and comprehensive coverage requirements for PageSpeed->Sheets style tasks.

## Recent Updates (2026-02-27)

- **Scheduled task write-verification hardening**: PageSpeed->Sheets scheduled executions now enforce write/read verification and expected-coverage checks (analyzed URLs vs rows written).
- **Same-pass deterministic recovery**: for PageSpeed->Sheets scheduled workflows, verification/timeout failures trigger deterministic backend fallback in the same execution pass.
- **Timezone-aware month tab resolution**: prompts like `select tab: current month in America/New_York timezone` now resolve the report tab dynamically by timezone (no hardcoded month tabs).
- **Chat behavior alignment**: chat no longer auto-routes PageSpeed requests to deterministic backend writeback; standard coordinator/browser routing remains intact.

## Recent Updates (2026-02-22)

- **Teach stop determinism**: stop now focuses the original recording origin before teardown and skips non-http(s) tabs when scanning CDP tabs.
- **Modal-state resilience**: recorder start/verify now returns a clear `modal_state_blocked` signal when native file chooser dialogs block Playwright evaluate.
- **No-empty-preview behavior**: stop now returns `no_events_captured` when no events are recorded, preventing ambiguous success paths with empty previews.
- **Status auto-rearm**: active teach sessions now attempt same-origin listener re-arming and preserve existing events after in-tab navigations.
- **Frontend stop hardening**: Teach stop uses a single-flight guard (`Stopping...` disabled button) and only deactivates session state on terminal stop outcomes.

## Recent Updates (2026-02-21)

- **Teach Margot upload reliability**: recording now captures `input[type=file]` events as first-class `file_upload` actions and persists deterministic `upload_file` steps.
- **Replay compatibility**: Ralph loop auto-normalizes legacy upload steps (`fill`/`type` + file-path placeholders) into deterministic uploads.
- **Safer execution**: recorded uploads now prime likely upload controls, fall back to `resume_path` when placeholders are unresolved, and return clearer upload failure reasons.
- **Upwork flow alignment**: deterministic Upwork flow definitions were updated to explicit `upload_file` actions for resume attach steps.

## Core Agents

### Coordinator

**Model**: xAI Grok 4.1 Fast (`x-ai/grok-4.1-fast`) via OpenRouter

Primary orchestrator with a 2,000,000-token context window. Runs a ReAct loop (Reason → Act → Observe → Repeat) for up to 30 iterations, routing queries to 140+ tools with parallel execution where safe. Uses a 4-tier tool selection strategy: purpose-built tools (including Desktop Commander file tools) → shell fallback → browser navigation → direct answer. Shell safety guardrails block destructive operations and gate risky commands behind user confirmation. Independent tools run concurrently via `asyncio.gather()` for 30-50% faster multi-tool workflows. Can autonomously generate, validate, and hot-register new Python tools via the skill system.

### Coding Agent Removal

The Freya coding subagent and its coding-practices RAG stack were removed from active runtime in March 2026. Historical implementation notes remain in deprecated ticket docs under `claude_tickets/coding-subagent/`.

### Browser Agent

**Model**: Gemini 3 Flash (loop) / Grok 4.1 Fast (orchestration)

Intelligent browser automation using the **Ralph Loop** pattern — a stateless observe-verify-decide-execute loop with fresh DOM context each iteration. Controls Chrome via Playwright MCP. Multi-step workflows are decomposed by a `BrowserOrchestrator` into cycles of `RalphLoop` executions. Features include modal-aware DOM snapshots, element blacklisting, loop detection, fallback strategies, and a skills framework for recorded flows.

**LOBSTER2 (2026-02-19) completion highlights**:
- Added deterministic browser failure taxonomy + trace artifacts (`failure_code`, `failure_origin`, `retry_class`, checkpoints).
- Added bounded self-healing loop (trace -> candidate build -> validation -> shadow replay -> decision) with persisted recovery state.
- Added deterministic Upwork adapter path and unified browser/runtime telemetry dimensions.
- Added eval + gate + scorecard tooling for release readiness (`run_lobster2_evals.py`, `run_lobster2_gates.py`, `lobster2_scorecard.py`).

### Nano Banana Pro — Image Generation

**Model**: Gemini 3 Pro Image (`gemini-3-pro-image-preview`) via Google AI Studio

Text-to-image generation, image editing, and multi-image blending. Supports resolutions up to 4K, multiple aspect ratios, text rendering, Google Search grounding, and professional camera controls. One-shot chat integration — toggle enables, image generates, toggle resets.

### Veo 3.1 — Video Generation

**Model**: Veo 3.1 (`veo-3.1-generate-preview`) via Google AI Studio

Text-to-video, image-to-video, and frame interpolation. Generates 4-8 second clips at 720p or 1080p with native AI-generated audio. Supports video extension up to 148 seconds total.

### Light Research V2

Subtopic-based research pipeline: Planning → Parallel Research → Synthesis. Decomposes queries into 2-4 focused subtopics, researches them concurrently, and produces a formatted report with citations. ~$0.01 per query, 30-90 seconds.

### Deep Research V2

Premium 4-agent research system with cross-pollination. Generates 4 distinct research angles, assigns them to independent agents, extracts summaries, then runs a second round where agents review each other's findings. Produces a synthesis with consensus/disagreement analysis. ~$0.016 per query, 2-3 minutes.

## Memory System

Mem0-inspired four-layer architecture achieving 26% accuracy improvement over baseline. All layers use PostgreSQL with pgvector for vector similarity search.

| Layer | Purpose | Storage | Key Feature |
|-------|---------|---------|-------------|
| **Short-Term** | Current conversation context | PostgreSQL | Auto-updating metadata, pinning, pagination |
| **Semantic** | Long-term facts, preferences, entities | pgvector (HNSW) | Deduplication at >0.95 similarity, confidence scoring |
| **Episodic** | Conversation summaries | pgvector (HNSW) | Importance scoring with boost/decay, hybrid search |
| **Procedural** | Learned workflows and patterns | pgvector + GIN | Success-rate weighted scoring, versioning |

Context retrieval target: <150ms. Embedding model: OpenAI `text-embedding-3-small` (1536 dims).

## Tool Services

| Category | Count | Includes |
|----------|-------|----------|
| **Google Cloud** | 68 | GA4 analytics, Search Console, Merchant Center, Gmail, Drive, Sheets, Calendar, PageSpeed |
| **GitHub MCP** | 26 | Repos, branches, commits, issues, PRs, code search |
| **Desktop Commander** | 21 | File read/write/search, directory listing, terminal processes |
| **Web Search** | — | Firecrawl (scraping, search, content extraction) |
| **Knowledge Sources** | 4 | arXiv, PubMed, Wikipedia, Stack Exchange |
| **ElevenLabs TTS** | — | Text-to-speech with multiple voices and streaming |
| **Nano Banana Pro** | 3 | Image generation, editing, blending |
| **Veo 3.1** | 3 | Text-to-video, image-to-video, frame interpolation |
| **Browser Control** | — | Playwright MCP, skills framework, Ralph Loop, 6 always-available lite tools |
| **Shell Safety** | — | Pre-execution analysis, destructive op blocking, confirmation gates |
| **Skill System** | 3 | Generator, validator, executor with hot-registration (max 20 skills, feature-flagged) |
| **Scheduled Tasks** | 9 API routes | create, run, pause, resume, stop, inspect, and manage automated workflows |

Scheduled tasks are the only supported proactive automation surface in the current product/runtime. The legacy heartbeat/watch subsystem has been retired.

Google Cloud uses two OAuth connections: **Mountain Meadow** (productivity — Gmail, Drive, Sheets, Calendar) and **Gate Depot** (marketing — GA4, GSC, GMC).

Google tool transport currently uses a local backend subprocess wrapper (not a required external Cloud Run MCP service), with a planned migration toward in-process direct runtime documented in `Ide-of-March-sprint/death-of-cloud-run/`.

## Research Tiers

| | Standard Chat | Light Research V2 | Deep Research V2 |
|---|---|---|---|
| **Architecture** | Single Grok call | Subtopic pipeline | 4 independent researchers |
| **Depth** | Single perspective | Subtopic decomposition | Angle-based with cross-pollination |
| **Criticism search** | Optional | Optional | Required |
| **Source credibility** | Basic | Basic | 4-tier assessment |
| **Report format** | Varies | Built-in `to_markdown()` | Structured with consensus |
| **Est. time** | 5-15s | 30-90s | 90-180s |
| **Est. cost** | ~$0.001 | ~$0.01 | ~$0.016 |

## Quick Start

### 1) Backend

```bash
cd margot-backend

python3.11 -m venv venv
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env

# Run migrations
alembic upgrade head

# Start API
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2) Web/Desktop UI

```bash
cd margot-ui
npm install
npm run dev
```

### 3) Tauri Desktop App (optional)

```bash
cd margot-ui
npm run tauri dev
```

### 4) iOS App (optional)

Open `IOS-APP/Margot.xcodeproj` in Xcode and run the `Margot` scheme.

## Environment Variables

Start with `margot-backend/.env.example`, then set at least:

```bash
OPENROUTER_API_KEY=...

# PostgreSQL
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=margot
POSTGRES_USER=margot
POSTGRES_PASSWORD=...
```

Common optional integrations:

- `OPENAI_API_KEY` — embeddings (text-embedding-3-small)
- `FIRECRAWL_API_KEY` — web search and scraping
- `GOOGLE_AI_STUDIO_API_KEY` — Nano Banana image gen, Veo 3.1 video gen
- `ELEVENLABS_API_KEY` — text-to-speech
- `GITHUB_TOKEN` — GitHub MCP tooling
- `REPLICATE_API_TOKEN` — legacy image generation

Runtime feature toggles (code defaults):

- `TASK_EXECUTOR_ENABLED=false` — scheduled-task executor disabled unless explicitly enabled
- `WORKER_MODE=off` — reminder worker disabled unless set to `colocated` or `dedicated`
- `ENABLE_SKILLS_V2=false` — Skills V2 selection/injection disabled unless enabled
- `ENABLE_GENERATED_SKILLS=false` — generated-skill tool runtime disabled unless enabled

## Core API Routes

| Method | Route | Description |
|--------|-------|-------------|
| `GET` | `/api/health` | Health check |
| `POST` | `/api/chat/completions` | Main chat (Coordinator, research, browser, image, video modes) |
| `POST` | `/api/images/generate` | Nano Banana image generation |
| `POST` | `/api/images/edit` | Nano Banana image editing |
| `POST` | `/api/images/blend` | Nano Banana image blending |
| `GET` | `/api/conversations` | Conversation list and history |
| `GET` | `/api/chat/conversations` | Legacy conversation list compatibility route (deprecated; use `/api/conversations`) |
| `GET` | `/api/chat/conversations/{conversation_id}` | Legacy conversation detail compatibility route (deprecated; use `/api/conversations/{id}`) |
| `DELETE` | `/api/chat/conversations/{conversation_id}` | Legacy conversation delete compatibility route (deprecated; use `/api/conversations/{id}`) |
| `POST` | `/api/google-cloud/connections/oauth/reconnect-productivity` | Slot-aware Gmail reconnect (`slot=work|personal`; routes to marketing/productivity OAuth paths) |
| `POST` | `/api/google-cloud/connections/oauth/cancel-slot` | Cancel active reconnect flow for a specific slot (`work` or `personal`) |
| `POST` | `/api/google-cloud/connections/oauth/cancel` | Cancel currently active OAuth flow (global fallback) |
| `POST` | `/api/files/upload` | File uploads |
| `POST` | `/api/recording/start` | Start Teach recording session |
| `POST` | `/api/recording/stop` | Stop recording and build deterministic steps |
| `POST` | `/api/recording/save` | Save recorded flow to skill JSON/markdown |
| `POST` | `/api/recording/cancel` | Cancel active recording session |
| `GET` | `/api/recording/status` | Get active recording session status |
| `POST` | `/api/light-research/start` | Light Research V2 |
| `POST` | `/api/deep-research-v2/start` | Deep Research V2 |
| `POST` | `/api/tts/stream` | ElevenLabs text-to-speech streaming |
| `GET` | `/api/browser/status` | Browser control connection status |
| `POST` | `/api/devices/register` | Legacy device registration (deprecated) |
| `POST` | `/api/devices/apns-token` | Register iOS APNs token |
| `GET` | `/api/skills` | List skills for the desktop library and slash menu |
| `POST` | `/api/skills` | Create a skill from structured metadata + markdown |
| `GET` | `/api/skills/{skill_name}` | Get skill detail with structured metadata |
| `PUT` | `/api/skills/{skill_name}` | Update a skill's canonical `SKILL.md` source |
| `DELETE` | `/api/skills/{skill_name}` | Delete a skill |
| `POST` | `/api/skills/refresh` | Rediscover skills from disk |
| `POST` | `/api/skills/debug-select` | Score skills for a task and inspect selection reasons |
| `POST` | `/api/skills/debug-partition` | Inspect inject/available/ignored skill tiers |
| `GET` | `/api/skills/config` | Read Skills V2 runtime configuration |
| `PATCH` | `/api/skills/config` | Update Skills V2 runtime configuration |
| `GET` | `/api/generated-skills` | List generated skills (self-extending) |
| `DELETE` | `/api/generated-skills/{name}` | Delete a generated skill |
| `GET` | `/api/scheduled-tasks` | List scheduled tasks for a user |
| `POST` | `/api/scheduled-tasks` | Create a scheduled task |
| `GET` | `/api/scheduled-tasks/{task_id}` | Get single scheduled task |
| `PATCH` | `/api/scheduled-tasks/{task_id}` | Update task prompt/schedule/options |
| `DELETE` | `/api/scheduled-tasks/{task_id}` | Delete scheduled task |
| `POST` | `/api/scheduled-tasks/{task_id}/pause` | Pause task (and request cancellation if running) |
| `POST` | `/api/scheduled-tasks/{task_id}/resume` | Resume paused task |
| `POST` | `/api/scheduled-tasks/{task_id}/run` | Trigger manual run |
| `POST` | `/api/scheduled-tasks/{task_id}/stop` | Stop current running execution |

## Additional Documentation

- [`agents.md`](agents.md) — full architecture, services, and update history
- [`margot-backend/prompts/README.md`](margot-backend/prompts/README.md) — prompt loading behavior and validation
- [`margot-backend/MODEL_CONFIGURATION.md`](margot-backend/MODEL_CONFIGURATION.md) — model configuration notes
- [`margot-backend/docs/runbooks/lobster2-operations.md`](margot-backend/docs/runbooks/lobster2-operations.md) — rollout, rollback, and triage playbook for browser autonomy
- [`february-sprint/call-of-the-lobster-2/LOBSTER2-IMPLEMENTATION-CONTRACT.md`](february-sprint/call-of-the-lobster-2/LOBSTER2-IMPLEMENTATION-CONTRACT.md) — contract and acceptance criteria for LOBSTER2 tickets 001-012

## License

Private project. All rights reserved.
