# Scheduled Tasks V2.1 - Runtime Setup UX and Timeout Prevention

## Problem

Scheduled Tasks runtime continuation exists in backend, but users still create or keep tasks in legacy `custom` runtime configurations (for example `timeout_seconds=120`, `continuation_enabled=false`), which causes avoidable timeout failures.

The current frontend preset picker is technically present, but it is not opinionated enough to prevent unsafe setup for long-running workflows.

We need a UX + API alignment that makes safe runtime behavior the default for any scheduled task, while still allowing advanced tuning.

---

## Goals

1. Make runtime setup intuitive for non-technical users on desktop and iOS.
2. Prevent avoidable timeout failures by default.
3. Support long-horizon tasks without requiring users to understand slice internals.
4. Keep advanced controls available for power users.
5. Preserve Scheduled Tasks as a standalone system (no heartbeat/watch coupling).

---

## Non-Goals

1. No changes to heartbeat/watch architecture.
2. No infinite/unbounded execution without hard caps.
3. No coordinator model change.

---

## User Experience Principles

1. **Safe by default**: new tasks should not default to 120s-only behavior.
2. **Simple language first**: "How long can this run?" not "slice timeout".
3. **Progressive disclosure**: presets first, advanced knobs only when requested.
4. **Recoverability**: timeout failures should suggest one-tap fixes.
5. **Parity**: desktop and iOS use equivalent runtime concepts and copy.

---

## Product Decisions

### 1) New Task Default Preset

- Default new scheduled tasks to `standard` (not `short`).
- Rationale: `standard` supports continuation and avoids common timeout traps for multi-tool workflows.

### 2) Preset Definitions (User-Facing)

Keep backend policy values from V2 runtime spec; expose user-facing language:

- `short`: quick tasks, no continuation (2 min max)
- `standard`: most tasks, continuation on (10 min slices, up to 30 min)
- `long`: heavy tasks, continuation on (30 min slices, up to 2 hr)
- `extended`: very long tasks, continuation on (60 min slices, up to 24 hr)
- `custom`: advanced manual runtime controls

Constraint:

- `short` preset max iterations must remain aligned with coordinator default (`settings.coordinator_max_tool_iterations`).

### 3) Custom Mode Visibility

- `custom` is hidden behind an explicit "Advanced runtime settings" toggle in create/edit forms.
- Non-advanced users only see 4 presets.

### 4) Timeout Recovery

When a task fails with timeout and is likely under-configured (`custom`, low timeout, no continuation), show a guided fix:

- "This task likely needs a longer runtime profile"
- Quick actions: `Set to Standard`, `Set to Long`, `Set to Extended`
- Optional combined action: `Set preset + Resume`

### 5) Legacy Task Upgrade Prompt

For existing tasks matching this risk profile:

- `execution_preset = custom`
- `timeout_seconds <= 120`
- `continuation_enabled = false`

show an inline warning badge in detail/list views with one-tap upgrade action.

Do not silently mutate existing tasks.

---

## UX Specification

## Desktop (`margot-ui`)

### Create Task Modal

Replace current "Execution Preset" select with a dedicated section:

- Section title: `Runtime`
- Prompt text: `How long can this task run before it should fail?`
- 4 selectable cards (Short, Standard, Long, Extended)
  - Show clear duration summary per card
  - Show "Recommended" badge on Standard

Advanced section (collapsed by default):

- Toggle label: `Advanced runtime settings`
- When expanded:
  - Include `Custom` option
  - Inputs:
    - `Attempt timeout (seconds)`
    - `Max tool iterations per attempt`
    - `Allow continuation across attempts`
    - `Max total runtime (seconds)`
  - Guardrail hints from backend caps

Validation UX:

- Inline errors for out-of-range values
- Show computed summary line under controls:
  - Example: `Runs in 10 minute slices, can continue up to 30 minutes total.`

### Edit Task (Desktop)

Add "Runtime" edit affordance in task detail panel:

- `Edit Runtime` button opens lightweight runtime editor modal
- Same preset cards + advanced toggle
- Saves via PATCH only runtime fields

### Run Now / Already Running

- Keep non-error info state when backend returns `already_running`.
- Copy: `Task is already running. Viewing current execution.`
- If `execution_id` present, jump/highlight that history item.

### Timeout-Specific UI

In detail panel when `last_error` is timeout-related:

- Show warning banner with root-cause hint and one-click actions:
  - `Use Standard`
  - `Use Long`
  - `Use Extended`
- Optional combined CTA: `Upgrade and Resume`

### List View Signals

For each task row, add compact runtime chips:

- Preset chip (`Standard`, `Long`, etc.)
- Continuation chip when enabled
- Risk chip when likely timeout-prone legacy config (`Legacy runtime`)

---

## iOS (`IOS-APP`)

### Create Task Sheet

Mirror desktop semantics with native iOS controls:

- Section title: `Runtime`
- Preset picker with explanatory footer text
- Default selection: `Standard`

Advanced section:

- Toggle row: `Advanced runtime settings`
- Reveal custom runtime fields only when enabled
- Keep form concise and mobile-friendly (Stepper + Toggle + numeric fields)

### Task Detail View

Add runtime status block:

- Preset + continuation status
- Attempt timeout + total runtime summary
- Timeout guidance card when `lastError` indicates timeout
- Quick actions: `Set Standard`, `Set Long`, `Set Extended`, `Resume`

### Run Now UX

- Handle `already_running` as info toast/banner, not error.
- Optionally scroll execution history to active execution.

---

## API and Backend Contract Requirements

Backend should support the frontend UX without frontend-only heuristics.

### Required API Behaviors

1. **Create default**:
   - If client omits `execution_preset`, backend defaults to `standard` for new tasks.
2. **Preset derivation parity**:
   - POST and PATCH both derive effective runtime values for non-custom presets.
3. **Custom validation**:
   - Enforce hard caps and return clear 422 detail messages.
4. **Run response**:
   - Preserve `task_id`, `execution_id` (nullable), `status`, `message`.
5. **Runtime risk hint** (optional but recommended):
   - Include a computed boolean field in task response:
     - `runtime_needs_upgrade` for legacy timeout-prone configs.

### Optional Convenience Endpoint (Nice-to-have)

- `POST /api/scheduled-tasks/{id}/runtime-upgrade`
  - Body: `{ "target_preset": "standard|long|extended", "resume": true|false }`
  - Enables one-call "Upgrade and Resume" UX.

---

## Copy Guidelines (User-Facing)

Use this terminology consistently:

- `Runtime preset`
- `Attempt timeout`
- `Can continue automatically`
- `Max total runtime`
- `This task timed out before completion`
- `Try a longer runtime preset`

Avoid exposing internal terms like "lease", "slice index", or "checkpoint" in primary UI.

---

## Migration and Rollout

## Data/Behavior Migration

1. Keep existing tasks unchanged by default.
2. Add runtime-risk detection for legacy custom tasks.
3. Surface upgrade actions in UI; do not auto-mutate silently.

### Rollout Plan

1. Backend defaults and validation updates.
2. Desktop runtime UX updates.
3. iOS runtime UX updates.
4. Runtime upgrade CTA and telemetry.

---

## Telemetry

Track:

- task create preset distribution (`short/standard/long/extended/custom`)
- timeout rate by preset
- upgrade CTA impressions and conversions
- resumed-after-upgrade success rate
- `already_running` run-now responses

Success target:

- Reduce timeout failures for newly created tasks by >= 60% versus pre-change baseline.

---

## Acceptance Criteria

1. New tasks default to `standard` on both desktop and iOS.
2. Users can choose runtime preset in <= 2 interactions in create flow.
3. Advanced/custom runtime controls are hidden by default and discoverable.
4. Timeout-prone legacy tasks show clear upgrade guidance and quick-fix actions.
5. Run-now `already_running` is presented as info (not error) on both platforms.
6. Backend still enforces hard caps and daily execution guardrails.

---

## Test Plan

### Backend

- Create task without `execution_preset` -> stored as `standard`
- PATCH preset changes derive effective runtime values correctly
- Custom values outside hard caps return 422 with actionable message
- Run-now `already_running` response remains stable and nullable-safe

### Desktop

- Runtime cards render and default to `standard`
- Advanced toggle reveals custom controls and validation
- Timeout banner appears for timeout-prone tasks
- "Upgrade and Resume" flow updates task and resumes successfully

### iOS

- Runtime picker defaults to `standard`
- Advanced controls hidden by default and function when enabled
- Timeout guidance card and quick actions work
- `already_running` run response handled as informational state

---

## Implementation Files (Expected)

Backend:

- `margot-backend/app/routers/scheduled_tasks.py`
- `margot-backend/app/workers/execution_presets.py`

Desktop:

- `margot-ui/src/components/ScheduledTasksPage.tsx`
- `margot-ui/src/services/scheduledTasksApi.ts`
- `margot-ui/src/styles/design-revamp.css` (or equivalent scheduled-task styles)

iOS:

- `IOS-APP/Margot/Views/ScheduledTasksView.swift`
- `IOS-APP/Margot/Services/APIClient.swift`

---

## Notes

- This document is a UX/behavior extension to `specs/scheduled-tasks-v2-runtime-continuations.md`.
- Runtime safety and intuitive setup are the primary outcomes; backend continuation architecture remains unchanged.
