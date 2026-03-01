# Scheduled Task Reliability Lessons

## Goal

Make scheduled tasks reliable, rerunnable, and auditable across all workflows, not just PageSpeed to Sheets.

## Core Principles

- Do not depend on large model context for scheduled reliability.
- Treat tool-verified mutations as truth; model prose is never proof.
- Keep AI-first behavior, but fail over quickly when verification fails.
- Design every recurring task to be idempotent.
- Prefer deterministic execution for high-risk writes.

## Universal Execution Contract

Every mutation task should follow this 5-step contract:

1) Plan/Collect
- Gather source data.
- Normalize into a temporary artifact (usually JSON).

2) Apply
- Write destination changes from artifact using deterministic mapping rules.

3) Verify
- Read back the exact written ranges/records.
- Compare expected vs actual.

4) Summarize
- Report counts only from verified writes.
- Never report model-inferred change counts as final truth.

5) Persist
- Store artifact path and verification metrics in execution metadata for replay/debug.

## Guardrails To Reuse Everywhere

- If prompt implies writes, require at least one successful write tool call.
- If writes occur, require read-back verification before success.
- If summary claims changes, require matching write evidence.
- If expected entity count is known, require coverage (`processed >= expected`).
- For known deterministic workflows, run fallback in the same execution pass when verification fails or timeout occurs.

## Idempotency Contract

Define idempotency before implementation:

- Stable identity key per record (task-specific).
- Upsert open records by identity; append only when no open match exists.
- Deterministic ID scheme where applicable (example: `GD-YYYY-MM-###`).
- Explicit completion semantics (do not reopen completed items unless requested).
- Reruns should refresh metrics/notes, not create duplicates.

## Time and Period Contract

- Resolve period from explicit timezone (example: `America/New_York`).
- Use one shared resolver for terms like current day/week/month.
- Always quote sheet/tab names safely in A1 notation.
- Validate tab existence and create if policy allows.
- Anchor period fields (like Date Found) to report period, not local machine drift.

## Fallback Strategy (Universal)

- AI-first execution remains default.
- Verification failure or timeout on known write workflow should trigger deterministic fallback.
- Fallback must include full read-back verification.
- Success status should only be set when fallback verification passes.

## Rollout Template For New Scheduled Tasks

For each new task, define:

- Task class: read-only, idempotent write, or high-risk write.
- Identity key.
- Expected count/coverage rule.
- Verification rule (what must be read back).
- Fallback adapter (if applicable).

## Minimum Test Matrix Per Task

At least 3 tests per scheduled workflow:

- Happy path: full success with verified writes.
- Partial-write failure: verify task fails when writes are missing/unverified.
- Rerun idempotency: rerun updates existing open records, no duplicates.

## Operational Rollout Plan

1) Dry run manually with realistic data.
2) Confirm summary matches verified writes.
3) Confirm rerun does not duplicate.
4) Enable scheduler in canary mode.
5) Monitor execution metrics and verification notes.

## Fill-In Template (Use Per New Scheduled Task)

Copy this block for each task before implementation:

```markdown
### Task: <name>

- Owner: <team/person>
- Class: <read-only | idempotent write | high-risk write>
- Trigger: <once/daily/weekly/monthly/interval/cron + timezone>

#### Inputs
- Source systems:
  - <api/tool/system>
- Required credentials/connections:
  - <connection type>
- Expected entities per run:
  - <count/rule>

#### Identity + Idempotency
- Identity key:
  - <field1 + field2 + ...>
- Upsert rule:
  - <how open rows are updated>
- Append rule:
  - <when to append new rows>
- Completion rule:
  - <when to mark complete / closed>

#### Plan -> Apply -> Verify
- Plan artifact path:
  - </tmp/...json or equivalent>
- Apply mapping:
  - <source fields -> destination fields>
- Verification readback:
  - <exact ranges/records>
- Success contract:
  - <what must be true to mark execution ok>

#### Guardrails
- Prompt implies writes: <yes/no>
- Must see write tool calls: <yes/no>
- Must verify readback: <yes/no>
- Coverage check:
  - <processed >= expected>

#### Fallback
- Deterministic fallback available: <yes/no>
- Trigger conditions:
  - <verification failure, timeout, etc.>
- Fallback verification contract:
  - <what fallback must prove>

#### Tests
- Happy path test:
  - <test name>
- Partial-write failure test:
  - <test name>
- Idempotent rerun test:
  - <test name>

#### Launch Checklist
- [ ] Dry run passes
- [ ] Readback matches summary
- [ ] Rerun shows no duplicates
- [ ] Canary run passes on schedule
- [ ] Alerts and metrics configured
```
