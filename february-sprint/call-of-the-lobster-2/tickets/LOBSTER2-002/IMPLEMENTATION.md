# LOBSTER2-002 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-002-shared-skill-selection-engine`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Consolidate selection calls behind `score_all_candidates` + `partition_skills` in both chat and browser runtimes.
2. Remove browser-local drift logic in `BrowserAgent.initialize_for_task` and `reeval_skills` where behavior diverges from coordinator.
3. Align browser_v2 loader scoring inputs with selector contract (task, URL domain, agent type, thresholds).
4. Add deterministic parity helper used by unit tests to compare runtime outputs.
5. Normalize logs for selection decisions (`runtime`, `task_hash`, `selected_names`, `token_usage`).

## Risk and rollback

- Risk: browser path may lose useful legacy heuristics for niche domains.
- Risk: coordinator may over-select browser-heavy skills if URL context is absent.
- Rollback: gate via `ENABLE_UNIFIED_SKILL_RUNTIME` and keep a compatibility shim for browser legacy selection while parity bugs are fixed.
