# LOBSTER2 Ticket Index

| Ticket | Title | Est. Hours | Upstream Dependencies | Critical Path |
|---|---|---:|---|---|
| LOBSTER2-001 | Unified Skill Inventory API | 6 | none | yes |
| LOBSTER2-002 | Shared Skill Selection Engine | 6 | 001 | yes |
| LOBSTER2-003 | Skill Capability Enforcement | 4 | 001, 002 | yes |
| LOBSTER2-004 | Browser Failure Taxonomy | 6 | 002 | yes |
| LOBSTER2-005 | Browser Trace Capture | 5 | 004 | yes |
| LOBSTER2-006 | Candidate Skill Builder from Trace | 6 | 001, 005 | yes |
| LOBSTER2-007 | Candidate Validation + Shadow Replay | 6 | 005, 006 | yes |
| LOBSTER2-008 | Upwork Adapter v1 | 8 | 002, 004 | yes |
| LOBSTER2-009 | Recovery Orchestrator Loop | 7 | 004, 005, 006, 007 | yes |
| LOBSTER2-010 | Eval Harness and Scenario Packs | 7 | 004, 008, 009 | yes |
| LOBSTER2-011 | CI/Pre-Release Quality Gates | 4 | 010 | yes |
| LOBSTER2-012 | Rollout, Telemetry, and Runbook | 5 | 001-011 | yes |

Total estimated effort: 70 hours (fits aggressive 6-day sprint at ~11.7h/day).

## Execution intent

- Primary chain: `001 -> 002 -> 004 -> 005 -> 006 -> 007 -> 009 -> 010 -> 011 -> 012`.
- Parallel lane A: `003` after `002` (policy hardening while trace/recovery work proceeds).
- Parallel lane B: `008` starts after `004` and feeds Pack B readiness.
- Implementation ambiguity is resolved in `LOBSTER2-IMPLEMENTATION-CONTRACT.md` and should be treated as authoritative, including autonomy uplift requirements embedded in tickets 001-012.
