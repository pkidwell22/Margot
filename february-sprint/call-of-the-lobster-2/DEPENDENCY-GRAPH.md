# LOBSTER2 Dependency Graph

```mermaid
flowchart TD
    T001[LOBSTER2-001\nUnified Skill Inventory]
    T002[LOBSTER2-002\nShared Selection Engine]
    T003[LOBSTER2-003\nCapability Enforcement]
    T004[LOBSTER2-004\nFailure Taxonomy]
    T005[LOBSTER2-005\nTrace Capture]
    T006[LOBSTER2-006\nCandidate Builder]
    T007[LOBSTER2-007\nValidation + Shadow Replay]
    T008[LOBSTER2-008\nUpwork Adapter v1]
    T009[LOBSTER2-009\nRecovery Orchestrator]
    T010[LOBSTER2-010\nEval Harness]
    T011[LOBSTER2-011\nCI/Release Gates]
    T012[LOBSTER2-012\nRollout + Runbook]

    T001 --> T002
    T001 --> T006
    T002 --> T003
    T002 --> T004
    T002 --> T008
    T004 --> T005
    T004 --> T008
    T004 --> T009
    T005 --> T006
    T005 --> T007
    T006 --> T007
    T006 --> T009
    T007 --> T009
    T008 --> T010
    T009 --> T010
    T010 --> T011
    T011 --> T012
    T001 --> T012
```

## Critical path notes

- Hard blockers for release gates are `004`, `008`, `009`, and `010`.
- `003` can run in parallel and should not delay eval harness work.
- If schedule slips, preserve sequence: taxonomy -> traces -> candidate loop -> evals -> gates -> rollout.
