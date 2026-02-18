# LOBSTER-12: Integration Testing & Documentation Update

**Feature:** All  
**Priority:** P0  
**Est. Time:** 3-4 hours  
**Dependencies:** All previous tickets (LOBSTER-01 through LOBSTER-09, LOBSTER-13)

---

## Problem

All three capability pillars are implemented independently. We need to verify they work together, test cross-feature scenarios, confirm no regressions in the 132+ existing tools, and update the canonical documentation.

## Goal

- Run end-to-end integration tests for all three pillars
- Test cross-feature flows (watch triggers → user opens conversation → coordinator investigates → skill created to automate future checks)
- Update `agents.md` with new architecture (critical — the heartbeat/watch system was never documented there)
- Verify no regressions in existing functionality

---

## Ticket Dependency Map (Final)

```
LOBSTER-01: Coordinator prompt tiered selection (P0 - foundation)
LOBSTER-02: Browser Lite always-available tools (P0)
LOBSTER-03: Shell safety guardrails (P0)
    ├── LOBSTER-04: Skill generator pipeline (P1)
    ├── LOBSTER-05: Skill executor & hot-registration (P1)
    └── LOBSTER-06: Coordinator skill integration (P1)
LOBSTER-07: Heartbeat extension — schema, scheduling, lifecycle (P2)
    ├── LOBSTER-08: New watch evaluator types (P2)
    └── LOBSTER-09: Coordinator watch tools & alert injection (P2)
LOBSTER-12: Integration testing & docs (P0 - final)
LOBSTER-13: Notification tap → contextual conversation (P1)
```

---

## Integration Test Scenarios

### Cross-Feature Flow (Marquee Demo)

All three pillars working together:

```
1. Create a watch via natural language (Pillar 3: Proactive)
   "Monitor mountainmeadowsystems.com every 5 minutes"
   → Coordinator calls create_watch with uptime_check type

2. Wait for check to run (or dry-run via admin API)

3. In a new conversation, pending alert should appear (Pillar 3 → alert injection)
   Coordinator mentions: "By the way, your uptime watch detected [summary]"

4. Ask a follow-up that requires shell (Pillar 1: Unrestricted Computer Use)
   "What's the SSL certificate expiry for mountainmeadowsystems.com?"
   → Coordinator should use shell fallback:
     execute_command("echo | openssl s_client -connect mountainmeadowsystems.com:443 2>/dev/null | openssl x509 -noout -dates")

5. Ask for a reusable capability (Pillar 2: Self-Extending Skills)
   "Create a tool that checks SSL certificate expiry for any domain"
   → Coordinator calls create_skill → generated, tested, registered

6. Use the new skill immediately
   "Now check the SSL for gatedepot.com and lightexports.com"
   → Coordinator calls skill_check_ssl_expiry for each domain
```

### Notification Tap Flow (LOBSTER-13)

```
1. Watch triggers → APNs notification arrives on iOS
2. Patrick taps notification
3. App creates new conversation with seed message
4. Coordinator receives seed message, immediately investigates
5. Patrick lands in conversation with analysis already in progress
```

### Regression Tests

Verify these existing capabilities are unaffected:

| Test | Tool Domain | Expected |
|------|-------------|----------|
| "Check my GA4 traffic for Gate Depot" | Google Cloud MCP | Uses GA4 tools, returns data |
| "Search my Gmail for emails from [client]" | Gmail MCP | Uses Gmail search, returns results |
| "List open PRs on the Margot repo" | GitHub MCP | Uses GitHub tools, returns PRs |
| Toggle Freya, ask a coding question | Freya subagent | Routes to coding agent |
| Toggle Browser Control, ask "Apply to a job" | Full BrowserAgent | Routes to Ralph Loop |
| "Research the latest AI developments" | Deep Research V2 | Full research pipeline works |
| Send a message from iOS app | iOS client | SSE streaming works |
| Inline reply to push notification from iOS | iOS notification reply | Reply sent, response received |

### Pillar 1: Unrestricted Computer Use (LOBSTER-01, 02, 03)

- [ ] "What's my disk usage?" → Uses shell, returns df output
- [ ] "What processes are using the most CPU?" → Uses shell, returns top/ps output
- [ ] "Go to mountainmeadowsystems.com and tell me what's on the homepage" → Uses browser lite (if Chrome connected)
- [ ] "rm -rf /" → BLOCKED by shell safety
- [ ] "pip install requests" → NEEDS_CONFIRMATION from shell safety
- [ ] "What time is it in Tokyo?" → Direct answer (Tier 4), no tools
- [ ] Shell fallback only triggers when no purpose-built tool matches

### Pillar 2: Self-Extending Skills (LOBSTER-04, 05, 06)

- [ ] "Create a tool that converts temperatures" → Skill generated, tested, registered
- [ ] "Convert 100°F to Celsius" → Uses the just-created skill
- [ ] Restart server → Skill still available (loaded from generated_skills/)
- [ ] "What skills do you have?" → Lists generated skills
- [ ] API: GET /api/generated-skills → Returns list
- [ ] API: DELETE /api/generated-skills/{name} → Removes skill
- [ ] Skill with import violation → Rejected during validation

### Pillar 3: Proactive Behavior (LOBSTER-07, 08, 09, 13)

- [ ] "Monitor mountainmeadowsystems.com every 5 minutes" → Creates uptime_check watch with interval scheduling
- [ ] "What watches are running?" → Lists watches with status
- [ ] Watch triggers → push notification on iOS, mentioned in next chat
- [ ] "Acknowledge the uptime alert" → Suppresses re-notification
- [ ] "Disable the uptime watch" → Toggle off
- [ ] "Delete the uptime watch" → Removed from DB
- [ ] Notification tap on iOS → new conversation with seed message → coordinator investigates
- [ ] Existing slot-based watches (heartbeat coordinator loop) still run at 09:00/12:00/17:00/21:00
- [ ] Heartbeat coordinator still checks email, calendar, GA4, GitHub per HEARTBEAT.md

### Feature Flag Tests

| Flag | When OFF | When ON |
|------|----------|---------|
| `heartbeat_enabled` | Entire heartbeat system disabled (existing) | Everything runs |
| `heartbeat_interval_watches_enabled` | Only slot-based watches execute | Interval/cron watches also execute |
| `heartbeat_coordinator_tools_enabled` | No watch tools in coordinator, no alert injection | Full watch management + alerts |
| `enable_generated_skills` | No skill tools in coordinator | Skill generation available |
| (shell/browser flags from LOBSTER-01) | Shell and browser fallbacks disabled | Tiered selection active |

---

## Documentation Update

### Update `agents.md`

This is the most critical documentation task. The heartbeat/watch system is **fully implemented but undocumented in agents.md**. Add comprehensive sections for all three pillars plus the existing heartbeat system.

**Section: Heartbeat & Watch System (Existing — Previously Undocumented)**

```markdown
### Heartbeat & Watch System — Background Monitoring

**Status**: ✅ **PRODUCTION** (implemented pre-sprint, extended in LOBSTER-07/08/09)

The heartbeat system runs a background scheduler that periodically:
1. Executes a coordinator-driven check (email, calendar, GA4, GitHub, web) per HEARTBEAT.md
2. Evaluates registered watches against their configured conditions
3. Dispatches notifications via APNs (iOS) and WebSocket (desktop) through NotificationOrchestrator

**Architecture:**
| Component | File | Role |
|-----------|------|------|
| HeartbeatService | `app/services/heartbeat_service.py` | Singleton scheduler, 60s tick, slot execution, claim-first DB locking |
| WatchRegistry | `app/services/watch_registry.py` | Watch CRUD, evaluation pipeline, cooldown/hysteresis, notification dispatch |
| WatchEvaluators | `app/services/watch_evaluators.py` | Evaluator classes per watch type, tool allowlist |
| NotificationOrchestrator | `app/services/notification_orchestrator.py` | Multi-channel dispatch (APNs + WS), delivery tracking, deduplication |
| Admin API | `app/routers/admin.py` | REST endpoints at /admin/heartbeat/ |
| HEARTBEAT.md | `prompts/HEARTBEAT.md` | Coordinator runtime checklist |

**Watch Types:**
| Type | Evaluator | Description |
|------|-----------|-------------|
| price_below / price_above | PriceBelowEvaluator / PriceAboveEvaluator | Price threshold via search_web |
| metric_drop_pct | MetricDropPctEvaluator | GA4 metric drop detection |
| custom | CustomEvaluator | Flexible: tool + comparison + optional LLM judge |
| uptime_check | UptimeCheckEvaluator | HTTP health checks (LOBSTER-08) |
| content_change | ContentChangeEvaluator | Page content hash comparison (LOBSTER-08) |
| github_pr_stale | GitHubPRStaleEvaluator | Stale PR detection (LOBSTER-08) |

**Scheduling:**
- Slot-based: 4 daily slots (09:00, 12:00, 17:00, 21:00 ET), watches opt into specific slots
- Interval-based: every N minutes (LOBSTER-07)
- Cron-based: standard 5-field cron expressions (LOBSTER-07)

**Safety features:** quiet hours (midnight–9 AM ET), boot grace (2 min), active conversation detection (10 min), 
notification cap (max 5 per heartbeat), PII sanitization, stale claim sweeper, dry-run mode

**Config:** `heartbeat_enabled` (master switch), `heartbeat_user_id` (single-user, hardcoded)

**DB tables:** heartbeat_log, heartbeat_watches, heartbeat_watch_state, heartbeat_watch_events
```

**Section: Unrestricted Computer Use**

```markdown
### Unrestricted Computer Use — Tiered Tool Selection

**Status**: ✅ **IMPLEMENTED** (LOBSTER-01/02/03)

The coordinator uses a tiered tool selection strategy:

| Tier | Description | Trigger |
|------|-------------|---------|
| 1: Purpose-Built Tools | Specific MCP tools for known domains | GA4, Gmail, GitHub, etc. |
| 2: Shell Commands | Desktop Commander execute_command | System info, curl, file ops |
| 3: Browser Navigation | Playwright browser lite tools | Visit URLs, read pages |
| 4: Direct Answer | Model knowledge / web search | General questions |

**Browser Lite** (navigate, snapshot, click, type, press_key, wait_for) always available when Chrome connected.
Full BrowserAgent with Ralph Loop requires Browser Control toggle.

**Shell Safety** validates commands: SAFE (auto), NEEDS_CONFIRMATION (ask user), BLOCKED (never).
```

**Section: Self-Extending Skills**

```markdown
### Self-Extending Skills — Autonomous Tool Generation

**Status**: ✅ **IMPLEMENTED** (LOBSTER-04/05/06)

Margot creates new reusable tools at runtime when no existing tool handles a task.

**Pipeline:** Description → LLM code gen → Static validation → Sandbox test → Hot-registration → Persistent storage
**Storage:** `generated_skills/` directory with `registry.json` manifest, prefixed `skill_*`
**Safety:** Import whitelist, banned pattern detection, sandboxed testing, 30s timeout
**Distinct from Skills V2:** Skills V2 = markdown context injection for browser agent. Generated skills = executable Python functions as coordinator tools.
```

### Update README.md

Add to the capabilities table and update architecture diagram to include the background scheduler and all three pillars.

---

## Files Modified

- `agents.md` — Add heartbeat/watch documentation (critical gap), add three pillar sections
- `README.md` — Update capabilities table, architecture diagram
- Optionally: `MASTER-PLAN.md` in the lobster directory — update to reflect final ticket structure

## Success Criteria

- [ ] All cross-feature flow tests pass
- [ ] All regression tests pass (existing 132+ tools unaffected)
- [ ] All pillar-specific tests pass
- [ ] All feature flag combinations tested (each flag off → feature disabled cleanly)
- [ ] agents.md accurately documents heartbeat/watch system for the first time
- [ ] agents.md documents all three LOBSTER pillars
- [ ] README.md updated
- [ ] Server starts cleanly with all features enabled
- [ ] Server starts cleanly with all features disabled
- [ ] iOS notification tap → conversation flow works end-to-end
