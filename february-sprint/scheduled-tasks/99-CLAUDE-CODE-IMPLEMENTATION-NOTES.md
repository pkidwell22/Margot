# Claude Code Implementation Notes (Reminder + APNs)

This file highlights common failure modes we expect during implementation and clarifies the intended defaults.

---

## High-Risk Ambiguities to Resolve Up Front

1. **Tool registration location**
   - Active tool list is assembled in `margot-backend/app/routers/chat.py` (`initialize_tools_cache()`).
   - Adding schema in another module alone does not expose tools.

2. **Notification identifier transition**
   - Existing WS/iOS path uses `notification_id`/`id`.
   - New model introduces `event_id` as canonical dedupe key.
   - During rollout, payloads must include both where possible.

3. **APNs acceptance semantics**
   - APNs HTTP `200` = accepted by provider, not user-seen or opened.
   - User interaction state comes from client `read`/tap callbacks.

4. **Concurrency assumptions**
   - Worker safety must rely on DB row locks + lease expiry.
   - In-memory locks are insufficient in multi-process deployment.

5. **Timezone handling**
   - Store all due times as UTC `TIMESTAMPTZ`.
   - Parse natural-language local times in app logic, then convert to UTC before persistence.

---

## Recommended Defaults (if not explicitly specified)

- Poll interval: 2 seconds
- Claim batch size: 100
- Lease duration: 30 seconds
- WS ack grace: 10 seconds
- Retry backoff: 2s, 10s, 30s, 2m, 10m (+jitter)
- Max delivery attempts: 5
- Dedupe cache on iOS: 500 event IDs, 24-hour TTL

---

## Backward Compatibility Rules

- Keep existing `send_notification` tool behavior working while introducing `create_reminder`.
- Keep WS route unchanged: `/api/ws/notifications`.
- Add fields to payload; do not remove legacy fields in first rollout.
- Preserve existing local notification path when app is active.

---

## Data Integrity Rules

- Use idempotency key uniqueness for reminder creation.
- Use event dedupe key for logical notification uniqueness.
- Record every channel attempt in `notification_delivery_attempts` (append-only semantics).
- Do not overwrite prior attempt rows; create a new row per retry attempt number.

---

## Security and Privacy Non-Negotiables

- Never log raw APNs tokens or auth keys.
- Store token hash for lookup and encrypted token for send path.
- Keep APNs `.p8` key in secret manager (or env path), never in repo.

---

## Implementation Order (Strict)

1. Schema + migration
2. Worker claim/retry/recovery
3. Tool contract (`create_reminder`) + chat integration
4. Orchestrator decision matrix
5. APNs provider service
6. Token APIs
7. iOS token registration
8. iOS dedupe/routing/read-ack
9. Reconnect backfill
10. Observability + rollout flags

Do not invert this order unless there is a strong reason.

---

## Quick PR Review Checklist

- [ ] Additive migrations only (with downgrade).
- [ ] Locking query uses `FOR UPDATE SKIP LOCKED`.
- [ ] Expired leases recovered on worker startup.
- [ ] APNs error mapping includes retryable vs permanent classes.
- [ ] WS/APNs payload includes `event_id`.
- [ ] iOS dedupe implemented with persistent fallback.
- [ ] Metrics/alerts/logging added with correlation IDs.
- [ ] Feature flags gate new behavior and support rollback.
