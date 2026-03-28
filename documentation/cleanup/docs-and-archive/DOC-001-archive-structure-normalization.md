# DOC-001 Archive Structure Normalization

## Goal

Clean up archive structure so historical documents are preserved intentionally instead of appearing as confusing active-directory noise.

## Why

The repo currently shows evidence of archive churn and duplicate nesting. That creates confusion during discovery and makes it harder to tell whether older documents are preserved intentionally or just drifting around the tree.

## Scope

- resolve `docs/archive` vs `archive/archive` duplication cleanly
- define one archive location and structure
- make sure historical docs are labeled as archive-only and not mistaken for active docs

## Acceptance Criteria

- there is one clear archive home
- moved historical docs preserve git history as cleanly as possible
- engineers no longer trip over duplicate archive trees in `git status`
