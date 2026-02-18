# Cleanup Sprint — Pre-LOBSTER Housekeeping

**Goal**: Remove dead code, wire up orphaned infrastructure, and reduce confusion in the codebase before the LOBSTER sprint adds 13 tickets worth of new code.

**Context**: During the LOBSTER fact-check audit, we discovered significant dead code, an orphaned prompt builder that three LOBSTER tickets need, and a 198KB God File (`chat.py`) that every LOBSTER ticket will modify. Cleaning this up first prevents compounding technical debt.

**Relationship to LOBSTER**: CLEANUP-01 and CLEANUP-02 should run before LOBSTER-01. CLEANUP-03 is a design document that can inform future refactoring but doesn't block LOBSTER.

---

## Tickets

| ID | Title | Priority | Est. Time | Blocks |
|----|-------|----------|-----------|--------|
| CLEANUP-01 | Dead Code Audit & Removal | P0 | 1-2 hours | CLEANUP-02 |
| CLEANUP-02 | Wire Coordinator Prompt Builder | P0 | 2-3 hours | LOBSTER-01, 06, 09 |
| CLEANUP-03 | chat.py Decomposition Plan | P1 | Design only | Post-LOBSTER refactor |
| CLEANUP-04 | LOBSTER Heartbeat Reconciliation | P0 | 2-3 hours | LOBSTER-07, 08, 09 |
| CLEANUP-05 | Execution Hardening + Loose Wires Audit | P0 | 2-3 hours | LOBSTER-01 |
| CLEANUP-06 | High-Confidence Dead Code Removal (Phase 2) | P0 | 1-2 hours | LOBSTER-01 |
| CLEANUP-07 | Loose-Wire and Drift Rewiring | P0 | 2-4 hours | LOBSTER-01 |
| CLEANUP-08 | Modernization Quick Wins (Warnings Hygiene) | P1 | 2-5 hours | CLEANUP-09 |
| CLEANUP-09 | Pydantic V2 Config Modernization | P1 | 0.5-1.5 days | CLEANUP-10 |
| CLEANUP-10 | Google GenAI SDK Migration | P1 | 1-3 days | CLEANUP-11 |
| CLEANUP-11 | Python Runtime Upgrade (3.9 -> 3.11) | P1 | 1-2 days | — |

---

## Modernization Execution Order (Strict)

Run these in exact sequence; do not reorder:

1. `CLEANUP-08`
2. `CLEANUP-09`
3. `CLEANUP-10`
4. `CLEANUP-11`

---

## Current Status (2026-02-17)

All modernization tickets in this sequence are complete:

| ID | Status | Completion Commit |
|----|--------|-------------------|
| CLEANUP-08 | Complete | `17f60fd` |
| CLEANUP-09 | Complete | `f295b4a` |
| CLEANUP-10 | Complete | `ee9ee0b` |
| CLEANUP-11 | Complete | `352a623` |

Backend validation after CLEANUP-11:
- Unit baseline remains green: 1092 passed, 1 skipped, 0 failed.
- Runtime baseline moved to Python 3.11.x.
- Python 3.9 `packages_distributions` shims removed from runtime paths.

---

## Key Discovery: Heartbeat/Watch System Exists

During filesystem inspection we confirmed that `heartbeat_service.py`, `watch_registry.py`, and `watch_evaluators.py` are **fully implemented production code** — not specs or stubs. The watch registry has full CRUD against a `heartbeat_watches` DB table, cooldown/hysteresis logic, and per-watch evaluation with timeouts. The heartbeat service runs on a schedule (09:00, 12:00, 17:00, 21:00 ET) with quiet hours, tool restrictions, and notification budgets.

This was undocumented in agents.md, which is why LOBSTER-07/08/09 were written as greenfield tickets. **Those tickets need to be re-evaluated** — they may be extending existing code rather than building from scratch. This should happen after CLEANUP-01 verifies the full scope of what's already implemented.

---

## Backend Codebase

`/Users/user/Projects/Margot/margot/margot-backend/`
