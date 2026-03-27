# Backend Runtime

## Purpose

This document maps the active backend runtime for Margot and distinguishes canonical paths from compatibility or legacy surfaces.

## Primary Entrypoints

- FastAPI app: `margot-backend/app/main.py`
- Main chat router: `margot-backend/app/routers/chat.py`
- Dev runner: `margot-backend/run_dev.py`

## Canonical Chat Flow

1. request enters `POST /api/chat/completions` in `margot-backend/app/routers/chat.py`
2. the router builds system/context messages and runtime options
3. model selection resolves through:
   - `margot-backend/app/services/models/catalog.py`
   - `margot-backend/app/services/models/profiles.py`
4. provider behavior is normalized by:
   - `margot-backend/app/services/models/adapters/openrouter_chat.py`
5. retry/fallback behavior is handled by:
   - `margot-backend/app/services/models/resilience.py`
6. tool execution routes through:
   - `margot-backend/app/routers/chat_tools.py`
7. trace events are emitted through:
   - `margot-backend/app/services/trace.py`

## Active Runtime Rules

- current default certified coordinator is configured in `margot-backend/app/config.py`
- streaming and non-streaming both use the same core chat route and runtime stack
- the active architecture is model-selectable coordinator routing, not a fixed single-model pipeline
- tool execution telemetry is emitted during normal tool execution, not as an optional debug-only layer

## Context Laundering

- canonical service: `margot-backend/app/services/context_launderer.py`
- compatibility shim: `margot-backend/app/services/tool_summarizer.py`
- active integrations:
  - `margot-backend/app/routers/chat.py`
  - `margot-backend/app/workers/task_executor.py`
  - `margot-backend/app/services/deep_research_v2/researcher_agent.py`

### Important Invariants

- laundering reduces reinjected tool payload size but preserves raw outputs for verification/logging
- Docs, Slides, and Sheets payloads stay exact for structure-aware follow-up work
- Deep Research V2 may pre-compress payloads upstream and mark them as already processed

## Trace Pipeline

- UI/SSE trace shaping: `margot-backend/app/services/trace.py`
- durable task/tool telemetry: `margot-backend/app/services/learning/trace_emitter.py`
- buffered trace storage model: `margot-backend/app/models/task_trace.py`

### Notes

- chat traces and learning traces are related but not identical concerns
- in-memory buffering exists before flush; startup/shutdown handling in `margot-backend/app/main.py` matters

## Research Runtimes

### Light Research

- router: `margot-backend/app/routers/light_research.py`
- main orchestration: `margot-backend/app/services/light_research/orchestrator_v2.py`
- active role: fast structured research path

### Deep Research V2

- router: `margot-backend/app/routers/deep_research_v2.py`
- main orchestrator: `margot-backend/app/services/deep_research_v2/main_orchestrator.py`
- active role: premium multi-agent research path

### Legacy / Compatibility

- legacy route: `margot-backend/app/routers/specialized_research.py`
- legacy package: `margot-backend/app/services/deep_research/`

Do not treat those legacy paths as the default surface for new work.

## Scheduled Tasks

- router: `margot-backend/app/routers/scheduled_tasks.py`
- executor: `margot-backend/app/workers/task_executor.py`
- runtime policy prompt: `margot-backend/prompts/scheduled_task_runtime_skill.md`

### Active Behavior

- due-task polling and claiming
- continuation slicing for long runs
- verification guardrails for mutating workflows
- shared tool execution and context laundering integration

### Important Invariants

- scheduled tasks are pinned to allowed scheduled-task coordinator runtime policy
- executor startup depends on config; it is not always running in every local session

## Skills System

- router: `margot-backend/app/routers/skills.py`
- manager: `margot-backend/app/services/skills_manager.py`
- selector: `margot-backend/app/services/skills_selector.py`
- prompt builder: `margot-backend/app/services/skills/prompt_builder.py`
- static skills directory: `margot-backend/skills/`

### Generated Skills

- router: `margot-backend/app/routers/generated_skills.py`
- registry: `margot-backend/app/services/skill_registry.py`
- generator: `margot-backend/app/services/skill_generator.py`
- storage: `margot-backend/generated_skills/`

### Important Invariants

- static-skill edits may require refresh through the skills API
- some skills settings can reload live, but feature-flag changes still require restart

## Prompt / Reload Gotchas

- coordinator prompt composition involves:
  - `margot-backend/app/services/coordinator_prompts.py`
  - `margot-backend/prompts/coordinator.txt`
- prompt files are not reliably hot-reloaded by ordinary dev-server file watching
- preferred safe path is backend restart or explicit admin reload endpoint

## What Is Canonical vs Not

### Canonical

- `margot-backend/app/routers/chat.py`
- `margot-backend/app/services/models/`
- `margot-backend/app/services/context_launderer.py`
- `margot-backend/app/services/trace.py`
- `margot-backend/app/workers/task_executor.py`
- `margot-backend/app/routers/skills.py`

### Compatibility / Legacy

- `margot-backend/app/services/tool_summarizer.py`
- `margot-backend/app/routers/specialized_research.py`
- `margot-backend/app/services/deep_research/`
- older chat-stream assumptions in stale docs that still refer to `/api/chat/stream` as the main path
