# BROWSER-006: Telemetry and Trace Logs

## Overview
Add structured tracing for all browser runs so failures are debuggable and skill/model tuning is data-driven.

## Priority
P1 - High

## Effort
~2 hours

## Dependencies
- BROWSER-001

---

## Requirements
1. Record per-step trace entries:
   - action, params, pre/post state, verification result, elapsed time
2. Persist traces as JSON to a local log folder (for now) and return a summary in the run result.
3. Include a unique run ID and step ID for replay.
4. Define a redaction and retention policy:
   - Mask emails, phone numbers, and addresses in snapshots
   - Hash URLs with query strings by default
   - Default retention 7 days unless explicitly opted in

## Implementation Notes
1. Use deterministic serialization so traces can be diffed across runs.
2. Avoid storing PII unless explicitly required by the task.
3. Add an opt-in flag for full snapshot capture when debugging.

## Success Criteria
1. A completed run produces a trace file and a short summary.
2. A failed run includes the exact step and verification reason.
