# Browser Agent v2 - Architecture

## Summary
Browser Agent v2 uses a structured planner/executor/verifier state machine to improve reliability and reduce hallucinated actions. The planner creates a short plan with explicit success criteria, the executor runs one step at a time with budgets, and the verifier confirms outcomes using multiple signals.

## Components
1. Planner
   - Input: task, current browser state, matched skills
   - Output: TaskPlan with explicit steps and success criteria

2. Executor
   - Runs plan steps sequentially
   - Enforces global step budget and per-step retry budget
   - Supports pause/resume for gated actions

3. Verifier
   - Confirms action outcomes using URL changes, element presence, modal state, and stable text markers
   - Provides structured failure reasons and recommendations

4. Skills
   - Reuse Skills V2 frontmatter format from margot-backend/skills
   - Browser-specific fields live under `browser:` namespace

5. Telemetry
   - Trace every action with before/after state, verification results, and timings
   - Redact PII by default, allow opt-in full snapshots

## Control Flow
1. Capture BrowserState
2. Planner creates TaskPlan
3. Executor performs step
4. Verifier checks step success
5. Loop until plan complete or budget exhausted

## Budgets
- Global step budget (per run)
- Per-step retry budget
- Model escalation caps (planner/executor/verifier)

## Safety Gates
Sensitive actions (login, posting, payments, destructive edits) require explicit confirmation and pause execution until approved.
