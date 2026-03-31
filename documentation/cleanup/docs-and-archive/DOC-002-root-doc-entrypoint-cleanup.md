# DOC-002 Root Doc Entrypoint Cleanup

## Goal

Make root-level documentation point clearly into the new documentation system without making historical or compatibility docs look canonical.

## Why

We now have a solid `documentation/` tree, but repo-level entrypoints and older adjacent docs can still compete for attention.

## Scope

- root `README.md`
- root `agents.md`
- legacy-labeled high-visibility docs like `CLAUDE.md`
- pointers into `documentation/architecture/`, `documentation/operations/`, and `documentation/cleanup/`

## Acceptance Criteria

- the correct entry docs are obvious to a new engineer
- historical docs do not present themselves as active architecture
- cleanup tickets and current runbooks are discoverable from the top level

---

## Status: Complete (2026-03-28)

### Done

- `README.md` and `agents.md` are current, well-structured entry points
- `CLAUDE.md` reduced to redirect stub: legacy architecture content removed,
  replaced with doc-location table pointing into `documentation/`.  OAuth
  re-establishment procedure retained (only copy with specific connection
  names, user IDs, emails, and client flags).
- Empty orphan `tool-call-frontend.md` deleted
- 3 stale absolute paths in `CLAUDE.md` fixed (`/Desktop/` -> `/Projects/`)
- Root doc cross-references verified (all link targets exist)
- `documentation/` tree is the clear system of record
