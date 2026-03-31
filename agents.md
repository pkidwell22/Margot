# Margot Architecture

This document is the high-signal reference for the current Margot codebase on the `Ides-of-March` branch.

It intentionally focuses on active runtime architecture and current product surfaces, not old implementation history.

## Repo Search Tooling

When exploring or auditing this codebase, prefer the indexed MCP tools when available:

- `jcodemunch` for code indexing, symbol search, references, dependency graphs, and code-context lookup across the repo
- `jdocmunch` for documentation indexing and section-level search inside `documentation/`
- `jdatamunch` for structured data inspection and querying when working with local CSV/Excel/Parquet/JSONL-style artifacts

These are the preferred search/orientation tools for repo-wide analysis because they surface higher-signal context than raw grep alone.

## System Overview

```text
Clients
├── margot-ui     React + TypeScript desktop/web app
├── IOS-APP       Native SwiftUI iOS app
└── API consumers SSE / REST clients

Backend
├── Chat coordinator runtime
├── Research runtimes (Light Research, Deep Research V2, legacy specialized research)
├── Scheduled task executor
├── Skills and generated-skills systems
├── Browser automation + recording flows
├── Tool integrations (Google Cloud, GitHub, file ops, search, media)
├── Memory system
└── Observability/admin endpoints
```

## Active Product Snapshot

### Desktop

- Streaming chat with inline reasoning and tool traces
- Trace UI includes optimistic next-step placeholders, animated step/tool reveal, and active-work autoscroll handoff from traces to the final assistant response
- Skill-first slash menu, Skills Library, and injection debugging
- Coordinator model picker backed by `/api/models/coordinator`
- Chat-scoped internet provider picker (`brave` / `firecrawl`)
- Grouped conversation history and search
- Scheduled Tasks surface
- Rich rendering for traces, markdown, charts, uploads, and generated media

### iOS

- SwiftUI chat with SSE streaming and uploads
- Skills Library, slash skill queueing, and grouped conversation history
- Tool trace summary/feed for standard chat sessions
- Advanced settings for reasoning, browser/media modes, coordinator model, and internet provider
- Scheduled Tasks view

### Backend

- Model-selectable coordinator runtime through OpenRouter adapters
- Context laundering for tool-result reinjection
- Memory-backed conversation context
- Browser control plus recording/flow tooling
- Google Cloud multi-connection runtime with native Docs report composition,
  section-aware updates, and document QA verification
- Scheduled-task execution with verification guardrails
- Light Research and Deep Research V2
- Nano Banana images, Veo video, and TTS

## Core Runtime

### Coordinator

Primary entry points:

- `margot-backend/app/routers/chat.py`
- `margot-backend/app/services/models/`
- `margot-backend/app/services/llm_service.py`

Current runtime path:

1. request arrives at `/api/chat/stream` or `/api/chat/completions`
2. selected model resolves through `ModelCatalog`
3. runtime config is derived from `ModelProfile`
4. `OpenRouterChatAdapter` normalizes provider behavior
5. coordinator executes a ReAct-style tool loop
6. tool results are laundered before reinjection when appropriate

Default certified coordinator:

- `x-ai/grok-4.1-fast`

Certified coordinator models in code:

- `x-ai/grok-4.1-fast`
- `anthropic/claude-sonnet-4.6`
- `google/gemini-3.1-pro-preview-customtools`

Fallback models currently in the catalog:

- `openai/gpt-5.4`
- `z-ai/glm-5`
- `minimax/minimax-m2.5`
- `minimax/minimax-m2.7`
- `moonshotai/kimi-k2.5`
- `xiaomi/mimo-v2-pro`
- `xiaomi/mimo-v2-omni`

Interactive coordinator resilience:

- pre-first-real-chunk failure classification
- one retry for selected transient failures
- fallback to default certified coordinator for selected model/provider failures
- provider reasoning is sanitized before trace emission and reinjection so
  empty/invalid thinking blocks do not poison subsequent tool-loop turns
- reasoning-required profiles are handled explicitly for providers/endpoints
  that reject disable payloads

Scheduled tasks do not participate in user-selected coordinator routing; they stay pinned to the default certified coordinator path.

## Context Laundering

Canonical service:

- `margot-backend/app/services/context_launderer.py`

Purpose:

- reduce coordinator/research context pressure by laundering large tool payloads before they are appended back as `role="tool"` content
- preserve raw outputs for verification, logs, and traces when needed

Integrated runtimes:

- streaming coordinator chat
- non-streaming coordinator chat
- scheduled task executor
- legacy deep research
- Deep Research V2

Current modes:

- `raw`
- `summary`
- `truncated`
- `already_processed`

Current strategies surfaced in traces/logs include:

- `structured_search_extract` for deterministic search-result compression
- `llm_summary` for helper-model summarization
- `fallback_truncate`, `pass_through`, `already_processed`, and `preserve_exact` for non-LLM paths

Current exact-preservation rule:

- Google Docs, Slides, and Sheets tool outputs bypass laundering and stay exact
  so the coordinator can safely plan structure-aware edits against full payloads

Deep Research V2 continues to use worker-side structured compression upstream and marks those results as already processed so the shared launderer does not summarize them again.

Config toggles in `margot-backend/app/config.py`:

- `context_launderer_enabled`
- `context_launderer_coordinator_enabled`
- `context_launderer_task_executor_enabled`
- `context_launderer_research_enabled`

Observability endpoint:

- `GET /api/admin/launderer-stats`

Trace metadata now persists both:

- `processing_mode`
- `processing_strategy`

## Research Runtimes

### Light Research

Primary files:

- `margot-backend/app/routers/light_research.py`
- `margot-backend/app/services/light_research/`

Current architecture:

- subtopic-based planning -> research -> synthesis pipeline
- used for faster structured research with progress events and markdown-style reporting

### Deep Research V2

Primary files:

- `margot-backend/app/routers/deep_research_v2.py`
- `margot-backend/app/services/deep_research_v2/`

Current architecture:

- 4 parallel researcher agents
- qualifying question phase when needed
- round 1 independent research
- summary extraction and cross-pollination
- final synthesis

Important note:

- worker compression is still source-aware and higher fidelity than generic laundering
- shared laundering now handles reinjection boundaries without double-summarizing worker output

Legacy route still present for backward compatibility:

- `margot-backend/app/routers/specialized_research.py`

## Scheduled Tasks

Primary files:

- `margot-backend/app/routers/scheduled_tasks.py`
- `margot-backend/app/workers/task_executor.py`
- `margot-backend/prompts/scheduled_task_runtime_skill.md`

Current status:

- this is the canonical proactive automation path
- legacy heartbeat/watch runtime is retired

Key runtime behavior:

- due-task polling and atomic claiming
- continuation slices for long executions
- cooperative cancellation
- verification guardrails for Sheets/file write workflows
- optional runtime skill injection
- context laundering before tool results are fed back into task-runner LLM context

## Skills

Primary files:

- `margot-backend/app/routers/skills.py`
- `margot-backend/app/services/skills_manager.py`
- `margot-backend/app/services/skills_selector.py`
- `margot-backend/skills/`

Current state:

- desktop and iOS both expose skills as a first-class product surface
- slash-command UX is skill-first
- backend supports listing, detail, refresh, config, debug-select, and debug-partition flows
- Skills V2 remains feature-flagged in config, but the active discovery/management APIs are present in the codebase

Generated skills runtime is also present:

- `margot-backend/app/routers/generated_skills.py`
- `margot-backend/app/services/skill_generator.py`
- `margot-backend/app/services/skill_registry.py`

## Browser and Recording

Primary files:

- `margot-backend/app/mcp/tools/browser_control.py`
- `margot-backend/app/services/browser_control/`
- `margot-backend/app/routers/browser.py`
- `margot-backend/app/routers/recording.py`
- `margot-backend/app/routers/flows.py`

Current state:

- browser automation remains an active runtime surface
- browser-control tasks route through browser agent services and Playwright-backed tooling
- Teach/recording flow endpoints are active and remain part of the codebase
- normal chat sessions explicitly prefer non-browser retrieval/research tools;
  browser control is reserved for explicit browser tasks, rendered-page
  inspection, or workflows that truly require page actions

## Memory System

Primary files:

- `margot-backend/app/services/memory/`
- `margot-backend/app/routers/memory.py`

Layers:

- short-term conversation memory
- semantic memory
- episodic memory
- procedural memory

Current note:

- `token_count` still exists in schema/service responses, but it is not an actively surfaced UI metric

## Tooling and Integrations

### Search and Web

- Brave Search is available for lower-cost `web_search`
- Firecrawl remains the default search/fetch provider and is still used by research/fetch-heavy flows

### Google Cloud

Primary files:

- `margot-backend/app/routers/google_cloud_connections.py`
- `margot-backend/app/services/google_cloud/`
- `margot-backend/app/mcp/google_cloud_client.py`
- `margot-backend/app/mcp/google_cloud_mcp_server.py`

Current note:

- Google tooling is backend-local; a separate Cloud Run MCP runtime is not required by the active code path
- multi-connection management is an active part of the system
- marketing vs productivity Google connection routing is active in the direct
  runtime
- Google Docs now has a first-class native authoring stack including:
  - `docs_compose_report` for structured report creation
  - `docs_append_to_section`, `docs_insert_section_after_heading`, and
    `docs_replace_section_by_heading` for section-aware updates
  - `docs_qa_check` for post-create/post-edit verification
  - native Docs formatting, tables, images, and markdown-import fallback tools

### Media

- image generation: `margot-backend/app/services/image_service.py`
- video generation: `margot-backend/app/services/video_service.py`
- TTS: `margot-backend/app/routers/tts.py`

## Key Backend Routes

Main registered routes in `margot-backend/app/main.py` include:

- `/api/chat/*`
- `/api/conversations/*`
- `/api/memory/*`
- `/api/admin/*`
- `/api/files/*`
- `/api/skills/*`
- `/api/scheduled-tasks/*`
- `/api/models/*`
- `/api/browser/*`
- `/api/recording/*`
- `/api/flows/*`
- `/api/ws/*` notifications websocket routes
- `/api/deep-research-v2/*`
- legacy/backward-compat research routes

High-signal routes:

- `POST /api/chat/stream`
- `POST /api/chat/completions`
- `GET /api/models/coordinator`
- `GET /api/admin/launderer-stats`
- `POST /api/deep-research-v2/start`
- `POST /api/scheduled-tasks`

## Client Notes

### Desktop (`margot-ui/`)

Important areas:

- `src/hooks/useChat.ts`
- `src/hooks/useTrace.ts`
- `src/components/ChatMessage.tsx`
- `src/components/trace/`
- `src/components/ScheduledTasksPage.tsx`

Current trace UX notes:

- reasoning/tool rows share a standardized grid layout for more stable widths during streaming
- active traces auto-scroll while work is in progress, then hand off to final assistant-response scrolling once text begins streaming
- search, analytics, email, file, and gcloud-derived tool rows use tighter icon/spacing rules for a more uniform trace list

### iOS (`IOS-APP/Margot/`)

Important areas:

- `Views/ChatView.swift`
- `ViewModels/ChatViewModel.swift`
- `ViewModels/AppSettings.swift`
- `Services/ModelCatalogService.swift`
- `Views/ToolTraceFeed.swift`
- `Views/ScheduledTasksView.swift`
- `Views/SkillsLibraryView.swift`

Current iOS defaults visible in code:

- canonical user ID normalization in `AppSettings`
- default internet provider is `brave`
- coordinator model selection is persisted via `selectedCoordinatorModel`

## What Is Not Active

- the Freya coding subagent is not part of the active runtime
- the old heartbeat/watch subsystem is retired

## Last Updated

- Reviewed against current branch code on 2026-03-23
