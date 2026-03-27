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

### Backend Reload Limits

- `margot-backend/run_dev.py` primarily watches `app/` Python files
- edits outside that watch scope may not restart the backend automatically

### Prompt Reload

- coordinator prompt files are not guaranteed to hot reload just because a file changed
- safe options:
  - restart backend
  - use `POST /api/admin/reload-prompt`

### Deep Research Prompt Cache

- Deep Research V2 prompt manager caches prompt content in memory
- safest assumption after prompt edits is restart/reload

### Skills Refresh

- static skill edits may require explicit refresh through the skills API
- some skills config can change live, but feature-flag changes still require restart

## Google Workspace Operational Notes

- active runtime is backend-local direct mode
- marketing vs productivity routing is active
- Docs work should default to API-first native Docs tools
- markdown-first Docs creation is fallback only

## Risk Warnings

- older docs still reference stale user identity patterns like `default-user`
- plain Vite and Tauri ports/workflows are easy to confuse; document which one you are using
- prompt-cache behavior can make changes look sticky even after code changes
