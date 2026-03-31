# Margot Agent Architecture

> **This file is a legacy compatibility stub.** It is not the system of record.
> All architecture, runtime, and operational documentation now lives in the
> locations listed below.

## MANDATORY: Reindex Before Work

**ALWAYS run these commands before doing ANY code planning, exploration, or editing.** Do not skip this step. Do not proceed without reindexing first.

```
invalidate_cache: { "repo": "local-margot" }
index_folder: { "path": "/Users/user/Projects/Margot/margot" }
```

Also index documentation for jDocMunch:
```
index_local: { "path": "/Users/user/Projects/Margot/margot/documentation" }
```

## Code Retrieval (jCodeMunch)

Use jcodemunch-mcp for ALL code lookups. Do NOT read full files when jcodemunch tools are available. This is not optional.

- Use `search_symbols` / `get_symbol` to find and retrieve code by symbol name.
- Use `get_repo_outline` or `get_file_outline` to explore structure before diving in.
- Use `get_symbols` for batch retrieval of related symbols.
- Use `search_text` for non-symbol content (TODOs, comments, config values).
- Only fall back to direct file reads when you need to edit a file or jcodemunch is unavailable.

## Documentation Retrieval (jDocMunch)

Use jdocmunch-mcp for documentation lookups instead of reading entire doc files.

- Use `search_sections` to find relevant doc sections by topic.
- Use `get_section` to retrieve a specific section by ID.
- Use `get_toc_tree` to understand documentation structure without loading content.

## Current Documentation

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
| Cleanup tickets | `documentation/cleanup/` |

---

## OAuth Connection Reestablishment

This procedure is kept here because it contains specific connection names,
user IDs, emails, and client flags not duplicated in the generic
`documentation/operations/google-workspace-runbook.md`.

**When to Reestablish**: When OAuth tokens expire or authentication fails (typically every 7 days if unused).

**Critical Details**:
- **User ID**: `c1d707fd-3cee-4ad4-a20d-3ba4eda2258e` (from `margot-ui/src/utils/userManager.ts`)
- **Backend must be running**: `localhost:8000`
- **Browser will auto-open**: You must complete authentication in the browser for each connection
- **Timeout**: 120 seconds per connection - complete auth before timeout

**Step-by-Step Process**:

1. **Delete all expired connections**:
```bash
cd ~/Projects/Margot/margot/margot-backend
./venv/bin/python -c "
import asyncio
from app.database import get_db_session
from sqlalchemy import text

async def delete():
    async with get_db_session() as db:
        result = await db.execute(
            text('DELETE FROM google_cloud_connections WHERE user_id = :user_id'),
            {'user_id': 'c1d707fd-3cee-4ad4-a20d-3ba4eda2258e'}
        )
        await db.commit()
        print(f'Deleted {result.rowcount} connections')

asyncio.run(delete())
"
```

2. **Reestablish Mountain Meadow (productivity)**:
```bash
curl -X POST "http://localhost:8000/api/google-cloud/connections/oauth/start?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e" \
  -H "Content-Type: application/json" \
  -d '{
    "connection_name": "Mountain Meadow Gmail",
    "connection_type": "productivity",
    "use_secondary_client": true
  }'
```
**Browser opens** -> Sign in with `[REDACTED_EMAIL]` -> Grant permissions -> Returns success JSON

3. **Reestablish Gate Depot (marketing)**:
```bash
curl -X POST "http://localhost:8000/api/google-cloud/connections/oauth/start?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e" \
  -H "Content-Type: application/json" \
  -d '{
    "connection_name": "Gate Depot Marketing",
    "connection_type": "marketing",
    "use_secondary_client": false
  }'
```
**Browser opens** -> Sign in with `[REDACTED_EMAIL]` -> Grant permissions -> Returns success JSON

4. **Verify both connections are active**:
```bash
curl -X GET "http://localhost:8000/api/google-cloud/connections?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e" | python3 -m json.tool
```

**Expected Output**:
```json
{
  "connections": [
    {
      "name": "Mountain Meadow Gmail",
      "connection_type": "productivity",
      "google_email": "[REDACTED_EMAIL]",
      "is_active": true,
      "is_default": true,
      "scopes": [12 scopes including gmail, drive, sheets, calendar]
    },
    {
      "name": "Gate Depot Marketing",
      "connection_type": "marketing",
      "google_email": "[REDACTED_EMAIL]",
      "is_active": true,
      "is_default": false,
      "scopes": [6 scopes including analytics, search console, merchant center]
    }
  ]
}
```

**Troubleshooting**:
- **"OAuth flow failed or timed out"**: Browser didn't complete auth in 120 seconds - run the curl command again
- **"duplicate key" error**: Connections already exist - run step 1 to delete them first
- **Browser doesn't open**: Check backend is running on `localhost:8000`
- **Wrong user_id**: Frontend uses UUID `c1d707fd-3cee-4ad4-a20d-3ba4eda2258e`, NOT "patrick" or "default-user"

**Client Secret Paths**:
- Productivity (Mountain Meadow): `/Users/user/Projects/Margot/margot/secrets/productivity.json`
- Marketing (Gate Depot): `/Users/user/Projects/Margot/margot/secrets/marketing/marketing.json`

**Files to Reference**:
- Backend OAuth service: `app/services/google_cloud/oauth_service.py`
- Connection manager: `app/services/google_cloud/connection_manager.py`
- Frontend user ID: `margot-ui/src/utils/userManager.ts` (PRIMARY_USER_ID constant)
