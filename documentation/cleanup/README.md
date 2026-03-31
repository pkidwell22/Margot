# Cleanup Roadmap

This directory contains the active architecture-cleanup roadmap and implementation tickets for refactoring Margot to be lighter, clearer, and more maintainable without sacrificing output quality.

## Goals

- remove accidental internal adapters and compatibility shims
- reduce ambiguity about canonical runtime paths
- tighten contracts between backend, web, and iOS
- simplify operational workflows and reload behavior
- keep exactness and verification where product quality depends on them

## Rules

- do not trade away result quality for superficial simplicity
- define the canonical contract before deleting a shim
- distinguish external boundary adapters from internal compatibility layers
- prefer one active path per job
- label historical/planning artifacts clearly

## Structure

- `00-OVERVIEW.md` - master roadmap, principles, and priority order
- `architecture/` - runtime-boundary and ownership cleanup tickets
- `adapters-and-shims/` - adapter/shim audit and removal tickets
- `trace-and-conversations/` - trace, persistence, and hydration cleanup tickets
- `google-workspace/` - direct-runtime and contract cleanup tickets
- `scheduled-tasks/` - executor and verification-boundary cleanup tickets
- `operations-and-reload/` - reload, refresh, and dev-workflow cleanup tickets
- `docs-and-archive/` - archive normalization and doc entrypoint cleanup tickets

## First Principle

If two internal layers only exist because old and new contracts disagree, fix the contract instead of preserving the adapter.
