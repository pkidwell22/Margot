# Margot Documentation

This directory is the system of record for project documentation beyond the root `agents.md` and `README.md`.

## Purpose

- document the active architecture, not old implementation history
- make workflows explicit so feature work is grounded and reviewable
- reduce ambiguity around which paths are canonical vs legacy
- support optimization work without sacrificing product quality

## Structure

- `00-project-reset.md` — current stabilization goals, principles, and next actions
- `architecture/` — subsystem maps and active runtime flows
- `operations/` — runbooks, reload/testing notes, and common workflows
- `standards/` — documentation standards, invariants, and engineering rules
- `inventory/` — active surfaces, ownership notes, and audit checkpoints
- `roadmap/` — short-term cleanup and optimization plans

## Documentation Rules

- prefer active/canonical paths over exhaustive history
- explicitly label deprecated, compatibility, or legacy paths
- note restart/reload requirements when behavior depends on import-time caching
- keep docs lightweight, high-signal, and update them alongside architectural changes

## Repo Indexing Tools

- use `jcodemunch` first for repo-wide code indexing/search, symbol lookup, references, and dependency tracing
- use `jdocmunch` for indexed search across `documentation/` instead of relying only on raw grep
- use `jdatamunch` for structured data inspection/querying when local project data artifacts are relevant

## Current Focus

1. keep architecture and operations docs aligned with the active branch code
2. record canonical vs compatibility paths as cleanup and follow-on work land
3. keep roadmap and inventory docs current enough for the next cleanup tranche
