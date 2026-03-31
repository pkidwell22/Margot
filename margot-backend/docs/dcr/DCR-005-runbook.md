# DCR-005: Cloud Run Decommission Runbook

## Prerequisites

DCR-004 (Shadow/Canary) AND DCR-006 (Productivity Tools) must both be complete.

---

## Pre-Decommission Checklist

- [ ] `GOOGLE_TOOL_RUNTIME_MODE=direct` has been the default for 7+ consecutive days
- [ ] `GOOGLE_TOOL_FALLBACK_ENABLED=true` with zero `[FALLBACK]` log events in 7-day window
- [ ] All registered tools pass direct-mode parity (derive count from runtime registry)
- [ ] Shadow comparison shows 100% parity for 7+ days (`[SHADOW_COMPARE] parity=True`)
- [ ] Task executor scheduled runs verified in direct mode (`source=task_executor` traces)
- [ ] Manual smoke test: run representative chat queries for each tool family (GA4, GSC, GMC, Gmail, Drive, Sheets, Calendar, PageSpeed)
- [ ] On-call rollback instructions tested

---

## Execution Steps

### Phase 1: Direct Mode Default (Day 0)

1. Set in `.env`:
   ```
   GOOGLE_TOOL_RUNTIME_MODE=direct
   GOOGLE_TOOL_FALLBACK_ENABLED=true
   GOOGLE_TOOL_CANARY_ENABLED=false
   ```
2. Restart backend
3. Monitor for 7 days

### Phase 2: Disable Subprocess Init (Day 7)

4. In `app/main.py`, the runtime initialization already gates subprocess vs direct via `get_google_runtime()`. Verify subprocess MCP process is NOT started when `mode=direct`.

5. Monitor for 7 more days.

### Phase 3: Disable Fallback (Day 14)

6. Set `GOOGLE_TOOL_FALLBACK_ENABLED=false`
7. Restart backend
8. Monitor for 3 days — any failures now surface immediately as errors (no silent fallback)

### Phase 4: Cloud Run Shutdown (Day 17)

9. Scale Cloud Run service to zero instances
10. Monitor for 7 days

### Phase 5: Full Decommission (Day 24)

11. Delete Cloud Run service
12. Revoke Cloud Run service account bindings
13. Remove Cloud Run billing alerts

---

## Post-Decommission Validation

- [ ] Chat queries for each tool family return correct results
- [ ] Task executor scheduled runs succeed (GA4 reports, Sheets writes, Gmail sends)
- [ ] Billing confirms reduced Cloud Run cost in next cycle
- [ ] No `[FALLBACK]` or `[SHADOW]` log entries (those codepaths are inactive)

---

## Emergency Rollback

At any point during decommission:

1. Set `GOOGLE_TOOL_RUNTIME_MODE=subprocess` in `.env`
2. Set `GOOGLE_TOOL_FALLBACK_ENABLED=true`
3. Restart backend
4. If Cloud Run was scaled to zero: re-enable instances
5. Verify tools work via subprocess path

**No code changes required for rollback.**

---

## Post-Decommission Cleanup (Follow-up Ticket)

Files to eventually remove after 30+ days of stable direct mode:

| File | Purpose | Safe to Remove |
|------|---------|---------------|
| `app/mcp/google_cloud_client.py` | Subprocess MCP client | After rollback window |
| `app/mcp/google_cloud_mcp_server.py` | 3,882-line MCP server | After rollback window |
| `SubprocessGoogleRuntime` class | Subprocess wrapper | After rollback window |
| `ShadowGoogleRuntime` class | Shadow comparison | After rollback window |
| `shadow_comparator.py` | Comparison logic | After rollback window |

**Do NOT remove during decommission window — retain for emergency rollback.**

---

## Architecture Docs to Update

- [ ] `CLAUDE.md` — Remove Cloud Run references, update tool execution flow
- [ ] `agents.md` — Update tool routing description
- [ ] `Ide-of-March-sprint/death-of-cloud-run/00-OVERVIEW.md` — Mark sprint complete
