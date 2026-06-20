# Margot

Margot is a multi-agent AI assistant platform with three active clients:

- `margot-backend/` — FastAPI backend, tool/runtime orchestration, workers, prompts, migrations, tests
- `margot-ui/` — React + TypeScript desktop/web client (also runs inside Tauri)
- `IOS-APP/` — Native SwiftUI iOS client

## Documentation

| What | Where |
|------|-------|
| Project overview and repo layout | `README.md` |
| Active architecture reference | `agents.md` |
| Documentation index | `documentation/README.md` |
| Backend runtime | `documentation/architecture/backend-runtime.md` |
| Client surfaces (desktop, iOS, web) | `documentation/architecture/client-surfaces.md` |
| Google Workspace and Docs | `documentation/architecture/google-workspace-and-docs.md` |
| Memory system | `documentation/architecture/memory-system.md` |
| Scheduled task lifecycle | `documentation/architecture/scheduled-task-lifecycle.md` |
| Local dev runbook | `documentation/operations/local-dev-runbook.md` |
| Reload matrix | `documentation/operations/reload-matrix.md` |
| Scheduled tasks runbook | `documentation/operations/scheduled-tasks-runbook.md` |
| Google Workspace runbook | `documentation/operations/google-workspace-runbook.md` |

## Getting Started

1. Copy `margot-backend/.env.example` to `margot-backend/.env` and fill in your API keys
2. Copy `margot-ui/.env.example` to `margot-ui/.env` and set your API URL
3. Follow the local dev runbook: `documentation/operations/local-dev-runbook.md`
