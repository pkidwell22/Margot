# LOBSTER2 Sprint Kanban

## Backlog

- none (all 12 tickets are scoped for this sprint).

## Ready

- LOBSTER2-001 Unified Skill Inventory API
- LOBSTER2-002 Shared Skill Selection Engine
- LOBSTER2-004 Browser Failure Taxonomy

## In Progress (start order)

1. LOBSTER2-001
2. LOBSTER2-002
3. LOBSTER2-004

## Next Up (parallel lanes)

- Lane A (runtime safety): LOBSTER2-003
- Lane B (trace/candidates): LOBSTER2-005 -> LOBSTER2-006 -> LOBSTER2-007
- Lane C (domain adapter): LOBSTER2-008

## Gate Buildout

- LOBSTER2-009 Recovery Orchestrator Loop
- LOBSTER2-010 Eval Harness and Scenario Packs
- LOBSTER2-011 CI/Pre-Release Quality Gates

## Release Hardening

- LOBSTER2-012 Rollout, Telemetry, and Runbook

## First 48-hour sequence

### Hours 0-12

- Implement LOBSTER2-001 and land parity tests for inventory.

### Hours 12-24

- Implement LOBSTER2-002 and validate coordinator/browser selector parity.
- Start LOBSTER2-004 taxonomy mapper skeleton in parallel.

### Hours 24-36

- Complete LOBSTER2-004 taxonomy integration.
- Start LOBSTER2-003 policy-mode enforcement in parallel.

### Hours 36-48

- Implement LOBSTER2-005 trace capture and replayable artifact output.
- Start LOBSTER2-008 adapter scaffolding (checkpoint state machine shell).
