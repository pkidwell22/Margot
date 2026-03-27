# Stale Doc Audit

## Purpose

Track older documentation that conflicts with or has been superseded by the current architecture documentation in `documentation/`.

## Audit Scope

This pass focused on higher-risk docs outside `documentation/` that are easy to mistake for current architecture references.

## Marked As Legacy

### `CLAUDE.md`

- reason: broad architecture narrative with stale counts, older service/path references, and superseded runtime assumptions
- replacement docs:
  - `documentation/architecture/backend-runtime.md`
  - `documentation/architecture/client-surfaces.md`
  - `documentation/architecture/google-workspace-and-docs.md`
  - `documentation/architecture/memory-system.md`

### `margot-backend/OAUTH_SETUP_GUIDE.md`

- reason: stale `default-user` examples, older MCP-oriented references, and outdated Google setup assumptions
- replacement docs:
  - `documentation/architecture/google-workspace-and-docs.md`
  - `documentation/operations/local-dev-runbook.md`

### Directory-local compatibility context docs

- `margot-backend/app/agents.md`
- `margot-backend/app/routers/agents.md`
- `margot-backend/app/services/agents.md`
- `margot-backend/app/mcp/agents.md`
- `margot-backend/app/services/memory/agents.md`
- `margot-ui/src/agents.md`

reason:

- these files are still useful as local context aids, but they are not the system of record
- some contain stale route/storage/runtime assumptions
- they now explicitly point readers to `documentation/` for active architecture

## Highest-Risk Conflict Patterns Found

- references to `/api/chat/stream` as the main canonical route
- references to `default-user` as the active user identity pattern
- older Google MCP/client assumptions presented as the preferred runtime
- stale storage references such as SQLite where current architecture uses PostgreSQL/JSONB/pgvector
- frontend dev assumptions that do not clearly distinguish plain Vite from Tauri dev flow

## Current Rule

- root `agents.md` and `README.md` remain high-level current entry docs
- detailed active architecture belongs under `documentation/`
- older non-canonical docs should be clearly labeled as legacy or compatibility references

## Follow-Up Candidates

- audit ticket/spec directories for docs that should be explicitly labeled historical or planning-only
- audit additional directory-local `agents.md` files for precision and current usefulness
- decide whether some legacy docs should eventually move into `archive/` rather than remain in active directories
