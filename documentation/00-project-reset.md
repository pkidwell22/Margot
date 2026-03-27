# Project Reset

## Why

Margot has accumulated meaningful product depth across coordinator/runtime logic, traces, research, Google Workspace, scheduled tasks, memory, desktop/web UI, and iOS. The project now needs a stabilization/documentation pass so future work lands on clear foundations instead of implicit knowledge.

## Current Goal

Spend the next couple of days making the project legible, lighter, and more intentional without reducing output quality or correctness.

## Working Principles

- one canonical path per job whenever possible
- document active vs legacy behavior explicitly
- optimize for clarity first, then speed and context efficiency
- preserve exactness where product quality depends on structured payloads
- avoid new feature expansion until the current architecture is mapped and reviewed

## What Success Looks Like

- every major subsystem has a current architecture doc
- operational gotchas and restart requirements are documented
- unclear ownership and duplicated paths are identified
- heavy workflows are ranked for simplification
- the team has a short prioritized roadmap for cleanup and optimization

## Immediate Workstreams

### 1. Architecture Mapping

- backend runtime and model flow
- trace/event pipeline
- Google Workspace and Docs stack
- research runtimes
- scheduled tasks and verification guardrails
- UI surfaces on desktop/web and iOS

### 2. Workflow Audit

- where logic is duplicated
- where active and legacy paths coexist unclearly
- where prompt/tool/runtime behavior is too implicit
- where debugging or iteration costs are too high

### 3. Optimization Plan

- reduce ambiguity
- reduce context and execution overhead
- keep exact payload handling where required
- simplify reload/test/debug workflows

## Deliverables

- documentation framework in `documentation/`
- subsystem docs under `documentation/architecture/`
- runbooks under `documentation/operations/`
- optimization backlog under `documentation/roadmap/`

## Guardrail

Do not call the project "organized" just because it has docs. The docs need to reflect actual code reality and help us remove confusion, weight, and drift.
