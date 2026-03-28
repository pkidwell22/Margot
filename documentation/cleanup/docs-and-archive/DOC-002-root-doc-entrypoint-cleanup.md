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
