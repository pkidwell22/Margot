# LOBSTER2-011 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-011-cipre-release-quality-gates`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Add gate config file for stage1/stage2/production thresholds.
2. Implement gate runner script that reads latest eval artifact or explicit report path.
3. Enforce non-zero exit and concise failure summary for CI usage.
4. Add optional GitHub workflow to run eval + gate on pull requests.
5. Document local pre-release gate command in backend README.

## Risk and rollback

- Risk: flaky scenarios cause frequent gate failures and developer friction.
- Risk: missing artifact path in CI jobs causes false negatives.
- Rollback: keep gate in warning-only mode temporarily while scenario stability is improved.
