# Architecture Cleanup Overview

## Objective

Refactor the codebase to reduce ambiguity, duplicated paths, accidental shims, and hidden operational behavior while preserving the quality bar that already exists in traces, Google Workspace, scheduled tasks, and product outputs.

## What "Cleaner" Means

- fewer internal compatibility layers
- clearer canonical ownership for each subsystem
- fewer route and runtime aliases
- more direct contracts between backend and clients
- better reload/debug behavior
- no loss of verification or output fidelity

## What Not To Do

- do not remove external boundary adapters that normalize third-party providers or platform differences
- do not remove exact Workspace payload preservation where Docs/Slides/Sheets depend on it
- do not chase fewer files at the expense of weaker contracts
- do not add new major features on top of undefined or duplicate paths

## Cleanup Facets

### 1. Architecture

- define canonical runtime boundaries
- mark compatibility paths explicitly
- remove old path ambiguity from active code surfaces

### 2. Adapters And Shims

- inventory every internal adapter/shim
- classify as keep, replace, or delete
- replace contract drift with direct contracts

### 3. Trace And Conversations

- unify live and persisted trace expectations
- reduce hydration/adapter drift
- make conversation persistence behavior easier to reason about across web and iOS

### 4. Google Workspace

- keep direct runtime canonical
- separate compatibility surfaces from active implementation ownership
- preserve API-first Docs workflows

### 5. Scheduled Tasks

- simplify executor/runtime boundaries
- make verification semantics explicit and easier to maintain

### 6. Operations And Reload

- reduce hidden restart/refresh behavior
- make local workflows predictable

### 7. Docs And Archive

- cleanly separate current documentation from historical material
- remove misleading doc entrypoints and archive sprawl

## Priority Order

1. adapter and shim audit
2. trace and conversation contract cleanup
3. Google direct-runtime boundary cleanup
4. scheduled-task verification/runtime cleanup
5. architecture ownership cleanup
6. reload/operations cleanup
7. docs/archive normalization

## Definition Of Done For This Cleanup Program

- every major subsystem has one documented active path
- internal compatibility shims are either removed or explicitly justified
- live vs persisted client behavior is documented and narrowed
- old route/doc/runtime assumptions are no longer quietly shaping current behavior
- operational expectations are easier to verify locally

## Initial Ticket Set

- `architecture/ARC-001-canonical-runtime-boundaries.md`
- `architecture/ARC-002-deprecated-route-and-entrypoint-retirement.md`
- `adapters-and-shims/SHIM-001-adapter-and-shim-audit.md`
- `adapters-and-shims/SHIM-002-retire-tool-summarizer-wrapper.md`
- `adapters-and-shims/SHIM-003-web-trace-hydration-adapter-removal.md`
- `trace-and-conversations/TRACE-001-unify-live-and-persisted-trace-contract.md`
- `trace-and-conversations/CONV-001-conversation-persistence-contract-cleanup.md`
- `google-workspace/GCLR-001-separate-direct-runtime-from-compatibility-surfaces.md`
- `google-workspace/GCLR-002-enforce-google-connection-routing-contract.md`
- `scheduled-tasks/TASK-001-executor-verification-contract-cleanup.md`
- `scheduled-tasks/TASK-002-runtime-preset-and-slice-boundary-cleanup.md`
- `operations-and-reload/OPS-001-reload-refresh-contract.md`
- `docs-and-archive/DOC-001-archive-structure-normalization.md`
- `docs-and-archive/DOC-002-root-doc-entrypoint-cleanup.md`
