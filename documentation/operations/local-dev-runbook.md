# Local Dev Runbook

## Backend

### Standard Setup

```bash
cd margot-backend
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
python run_dev.py
```

### Helper Script

From repo root:

```bash
./dev.sh backend
./dev.sh status
./dev.sh kill
./dev.sh clean
```

## Frontend

### Plain Web / Vite

```bash
cd margot-ui
npm install
npm run dev
```

### Tauri Dev Shell

```bash
cd margot-ui
npm run tauri dev
```

Or from repo root:

```bash
./dev.sh frontend
```

## iOS

- open `IOS-APP/Margot.xcodeproj` in Xcode
- run the `Margot` scheme

### Important Note

- `IOS-APP/Margot/Utilities/Constants.swift` defaults to a non-local backend URL in code
- local backend testing may require updating the server URL through app settings or code

## Health And Core Verification

Useful routes:

- `GET /api/health`
- `GET /api/models/coordinator`
- `POST /api/chat/completions`

## Browser Automation Dev Notes

- active browser automation routes through `BrowserUseAgent`
- canonical browser connection strategy is `cdp_url`, so local browser-control work normally expects a Chrome instance launched with remote debugging on port `9222`
- practical preferred launch shape:

```bash
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222 --user-data-dir="$HOME/.margot-chrome"
```

- `system_chrome` exists as a config fallback, but it is not the preferred operational path
- `/api/browser/*` is a readiness/status surface, not the main automation entrypoint
- `/api/recording/*` remains mounted but is intentionally non-functional after BAR-005 pending a future replatform on Browser Use

## Test Entry Points

### Backend

```bash
cd margot-backend
pytest
```

Project notes:

- pytest defaults are in `margot-backend/pytest.ini`
- CI currently focuses on `tests/unit/`
- ad hoc root-level scripts/tests exist but are not the canonical main test path

### Frontend

```bash
cd margot-ui
npm run lint
npm run typecheck
npm run build
npm run test
```

### Skills Validation

```bash
cd margot-backend
python scripts/validate_skills.py
```

## Reload And Cache Gotchas

See **[Reload Matrix](reload-matrix.md)** for the complete subsystem-by-subsystem reference.

Quick summary of the most common surprises:

- **Python code in `app/`** auto-restarts via uvicorn file watcher
- **Prompt edits** (`prompts/coordinator.txt`) do NOT auto-restart — use `POST /api/admin/reload-prompt`
- **Skill edits** (`skills/*/SKILL.md`) do NOT auto-restart — use `POST /api/skills/refresh`
- **Deep Research prompts** have an in-memory cache with no HTTP clear endpoint — restart backend
- **`.env` changes** require backend restart (pydantic-settings reads once at import)
- **Frontend `VITE_*` env** vars are compile-time — restart Vite dev server

## Google Workspace Operational Notes

- active runtime is backend-local direct mode
- marketing vs productivity routing is active
- Docs work should default to API-first native Docs tools
- markdown-first Docs creation is fallback only

## Risk Warnings

- older docs still reference stale user identity patterns like `default-user`
- plain Vite and Tauri ports/workflows are easy to confuse; document which one you are using
- prompt-cache behavior can make changes look sticky even after code changes
