# TICKET-11: Test Matrix (Unit, Integration, E2E)

**Priority**: High  
**Effort**: 120 minutes  
**Risk**: Medium (cross-system behavior)  
**Status**: Ready for Implementation  
**Depends on**: TICKET-01 through TICKET-10

---

## Overview

Define and implement a complete automated + manual test matrix for scheduled reminder execution and multi-channel delivery.

---

## Unit Tests

Backend:
- reminder state transitions
- claim/lease logic and expired lease recovery
- backoff calculation + jitter bounds
- idempotency key behavior
- APNs response mapping (`retryable` vs `permanent`)

iOS:
- payload parsing with new keys (`event_id`, `reminder_id`)
- dedupe cache behavior
- tap/reply routing extraction

Suggested backend unit test files to add:
- `margot-backend/tests/test_reminder_scheduler.py`
- `margot-backend/tests/test_notification_orchestrator.py`
- `margot-backend/tests/test_apns_service.py`
- `margot-backend/tests/test_device_push_tokens.py`

---

## Integration Tests

- create reminder -> due worker dispatch -> event/attempt rows created
- WS connected case -> WS accepted path
- WS unacked grace timeout -> APNs fallback attempt created
- WS unavailable -> APNs immediate path
- reconnect backfill flush with watermark

Suggested integration tests to add:
- `margot-backend/tests/integration/test_reminder_dispatch_flow.py`
- `margot-backend/tests/integration/test_ws_apns_fallback.py`
- `margot-backend/tests/integration/test_notification_reconnect_backfill.py`

---

## E2E Matrix

Required scenarios:
1. App active foreground: WS fast path + local display.
2. App background/suspended: APNs arrives, open to correct conversation.
3. App force-quit: APNs still arrives, open flow works.
4. Network drop + reconnect: missed events replay and dedupe clean.
5. Token invalidated by APNs: backend disables token, no infinite retries.

Expanded matrix:

| Scenario | App state | Expected channel | Expected outcome |
|----------|-----------|------------------|------------------|
| Due reminder while active | foreground | WS | WS message + single local display |
| Due reminder while backgrounded | background | APNs | Push appears, deep links correctly |
| Due reminder while force-quit | terminated | APNs | Push appears, open resumes chat |
| WS stale but connected | foreground/stale | WS then APNs | APNs fallback only after grace timeout |
| Reconnect after outage | reconnecting | WS replay | unacked events replay once |

---

## Validation Commands

Backend examples:
- `cd /Users/user/Projects/Margot/margot/margot-backend && ./venv/bin/pytest tests/test_chat_integration.py -q`
- `cd /Users/user/Projects/Margot/margot/margot-backend && ./venv/bin/pytest tests/integration -q`
- `cd /Users/user/Projects/Margot/margot/margot-backend && ./venv/bin/pytest tests -k "reminder or notification or apns" -q`

iOS:
- XCTest coverage for notification parsing and routing helpers.
- Manual runbook for background/suspended/terminated states on device.

iOS build + run sanity:

```bash
cd /Users/user/Projects/Margot/margot/IOS-BROWSER/Margot
xcodebuild -scheme Margot -sdk iphonesimulator -destination 'platform=iOS Simulator,name=iPhone 17 Pro' build
```

---

## Manual QA Runbook (Must Execute)

1. App foreground, WS connected: trigger immediate send -> verify no APNs duplicate.
2. Put app in background: trigger reminder -> verify APNs banner/tap routing.
3. Force-quit app: trigger reminder -> verify APNs delivery.
4. Disable network before due time, then reconnect: verify replay flush once.
5. Inject invalid token in DB and send APNs: verify token deactivation.

---

## Claude Code Pitfalls / Clarifications

- Do not rely only on simulator for APNs validation; simulator is insufficient for terminated-app push behavior.
- Add deterministic clocks/time overrides in tests to avoid flaky due-time assertions.
- Separate assertion layers: event creation, attempt status, client display/dedupe, ack/read callbacks.

---

## Success Criteria

- [ ] Unit coverage includes scheduler, retries, APNs mapper, dedupe.
- [ ] Integration tests cover WS/APNs decision branches.
- [ ] E2E checklist passes on real iOS device for terminated-app APNs delivery.
- [ ] Regression: existing WS-only active-session behavior still works.
