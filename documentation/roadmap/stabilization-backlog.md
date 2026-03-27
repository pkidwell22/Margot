# Stabilization Backlog

## Objective

Make the project easier to understand, lighter to operate, and easier to evolve without reducing accuracy or output quality.

## Phase 1: Documentation And Ground Truth

- finish first-wave architecture docs
- document canonical runtime paths vs compatibility paths
- document reload/cache behavior and local-dev reality
- document Google Workspace product intent and routing invariants

## Phase 2: Architecture Drift Review

- identify stale docs that conflict with code reality
- identify duplicate or overlapping paths in runtime/tooling
- identify areas where UI and backend contracts are loosely aligned rather than explicit
- identify where active vs legacy status is currently implicit

## Phase 3: Workflow Simplification

- reduce unnecessary duplicated runtime paths
- simplify prompt/skill reload expectations where possible
- reduce trace/render dual-path confusion where practical
- make operational verification more consistent across subsystems

## Current High-Value Hotspots

### 1. Documentation Drift

- old docs and setup guides still reference stale assumptions
- active architecture needs a single reliable place to live

### 2. Trace/UI Consistency

- live and persisted trace rendering are not yet perfectly unified
- web and iOS trace implementations are aligned in intent but not in architecture

### 3. Runtime Ambiguity

- Google direct runtime is canonical, but compatibility layers still exist nearby
- some prompt/skill/runtime behavior still depends on implicit caches or startup-time registration

### 4. Operational Clarity

- local web, Tauri, backend, and iOS all have different startup assumptions
- engineers need one runbook that explains what actually reloads and what does not

## Guardrails

- do not remove exact-payload preservation where Docs/Slides/Sheets need it
- do not chase lightweight execution by degrading output fidelity
- do not add major new features on top of undocumented ambiguous paths

## Definition Of Better

- fewer overlapping paths
- clearer canonical file ownership
- less hidden runtime behavior
- easier debugging
- lower cognitive overhead for feature work
