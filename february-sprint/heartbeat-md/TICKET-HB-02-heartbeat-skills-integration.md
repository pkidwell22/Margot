# TICKET-HB-02: Heartbeat Skills V2 Integration

**Priority**: High
**Effort**: 3-5 hours
**Risk**: Medium (runtime wiring, tool safety)
**Status**: Ready for Implementation
**Depends on**: `TICKET-01-heartbeat-service.md`

---

## Overview

Heartbeat currently runs its own ReAct loop but does not run the same Skills V2 preparation path used by chat requests. This ticket adds Skills V2 support to heartbeat runs so site-specific skills (for example, Amazon price checks or Sheets tracking workflows) can be selected and loaded during heartbeat execution.

---

## Problem

- Heartbeat cannot auto-select relevant skills from `skills/` today.
- `read_skill` is not wired in heartbeat context, so available skills cannot be loaded on demand.
- Skill-driven workflows are inconsistent between chat and heartbeat runs.

---

## Goals

- Reuse Skills V2 selection for heartbeat runs via `prepare_skills_for_request(...)`.
- Inject selected skill context into heartbeat prompt execution.
- Support `read_skill` safely in heartbeat mode with request-scoped validation.
- Keep heartbeat tool safety constraints (allowlist, caps, timeout, no conversation writes).

---

## Implementation

### 1) Add skills preparation to heartbeat run

In `app/services/heartbeat_service.py` inside `_run_coordinator(...)`:

- Build a task string from current heartbeat checklist + run context.
- If `settings.enable_skills_v2` is enabled, call:
  - `prepare_skills_for_request(task=..., user_id=settings.heartbeat_user_id)`
- Inject returned `skill_context` into model messages as a separate context message.
- Preserve behavior when skills are disabled or preparation fails (continue heartbeat safely).

### 2) Support `read_skill` in heartbeat loop

- Add `read_skill` to heartbeat-allowed tools only when Skills V2 is enabled.
- Intercept `read_skill` tool calls in heartbeat loop and route through:
  - `handle_read_skill(skill_name, request_context)`
- Use request-scoped `ChatRequestContext` so only selected `available_skills` can be loaded.

### 3) Enforce tool safety intersection

- Keep global heartbeat tool allowlist as hard cap.
- If skill metadata includes `allowed_tools`, apply intersection:
  - `effective_allowed = HEARTBEAT_ALLOWED_TOOLS ∩ skill_allowed_tools`
- Skills must never expand heartbeat permissions.

### 4) Observability

Log structured events:

- `[HEARTBEAT][SKILLS] prepared` with selected/available counts
- `[HEARTBEAT][SKILLS] read_skill loaded=<name>`
- `[HEARTBEAT][SKILLS] read_skill denied=<name>`

Do not log raw skill bodies in production logs.

### 5) Exact integration points (do not improvise)

- Import and reuse these existing chat runtime helpers:
  - `prepare_skills_for_request`
  - `ChatRequestContext`
  - `handle_read_skill`
- Keep imports function-scoped inside heartbeat runtime methods to avoid import-order/circular issues.
- Continue using heartbeat's non-streaming loop; do not call `/api/chat` internally.

Pseudo-flow inside heartbeat `_run_coordinator(...)`:

1. Build heartbeat task text from checklist/time context.
2. `skill_context = ""`, `request_context = ChatRequestContext()`.
3. If `settings.enable_skills_v2`: call `prepare_skills_for_request(...)`.
4. Add `skill_context` as separate message before tool loop.
5. Build effective tool list:
   - Base: heartbeat allowlist
   - Add `read_skill` only when Skills V2 is enabled
   - Apply intersection with skill `allowed_tools` hints (never expand permissions)
6. During tool execution:
   - If tool name is `read_skill`: call `handle_read_skill(...)` with request context
   - Else route through existing `execute_tool_call(...)`
7. Preserve heartbeat timeout and notification cap behavior.

### 6) Coding-agent tripwires (common failure modes)

1. **Do not bypass `handle_read_skill(...)`**
   - `execute_tool_call(...)` alone does not enforce request-scoped skill availability.
2. **Do not assume tool call object shape**
   - Handle both object-style and dict-style tool call payloads defensively.
3. **Do not mutate global allowlists in-place**
   - Build per-run copies for effective allowlist computation.
4. **Do not fail heartbeat if skills prep fails**
   - Fall back to no-skill mode and continue run safely.
5. **Do not write conversations/messages**
   - Heartbeat is background automation, not a chat session.
6. **Do not remove `user_id` from tool execution context**
   - `send_notification` and connection-routed Google tools depend on it.

### 7) Files expected to change

- `margot-backend/app/services/heartbeat_service.py`
- Optional tests under `margot-backend/tests/` for heartbeat + skills runtime coverage

---

## Acceptance Criteria

- [ ] Heartbeat runs select skills with the same scoring pipeline used by chat.
- [ ] `read_skill` works in heartbeat context only for request-approved skills.
- [ ] Disallowed skill names return structured tool errors and heartbeat continues safely.
- [ ] Skill metadata cannot widen tool access beyond heartbeat allowlist.
- [ ] Heartbeat remains non-streaming and does not write chat conversations/messages.

---

## Required Tests

1. **Skills disabled path**
   - `enable_skills_v2=false` -> heartbeat runs without skill prep and without `read_skill`.
2. **Skill preparation path**
   - Matching skill is selected and injected for a known heartbeat task.
3. **`read_skill` allow path**
   - Available skill can be loaded once and added to context.
4. **`read_skill` deny path**
   - Unavailable skill name returns controlled error.
5. **Permission boundary**
   - Skill with broader `allowed_tools` cannot call tools outside heartbeat allowlist.
6. **No conversation side effects**
   - Heartbeat run produces no `conversations`/`messages` rows.

---

## Out of Scope

- Watch-rule persistence and threshold logic (handled in `TICKET-HB-03`).
- UI for managing skills or heartbeat watches.
