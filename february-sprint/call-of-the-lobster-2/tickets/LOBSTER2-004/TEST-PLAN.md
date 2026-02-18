# LOBSTER2-004 Test Plan

## Unit tests

- Add taxonomy mapping tests for all canonical codes.
- Add retriable/non-retriable classification tests for each code.

## Integration tests

- Extend Ralph/orchestrator tests to validate final payload includes `failure_code` and `retriable`.
- Add browser_v2 mapping tests so `FailureReason` enum maps to canonical contract.

## Eval checks

- Pack C unknown-domain scenarios must output explicit blocker taxonomy and message.

## Exit criteria

- 100% code-path coverage for taxonomy mapper.
- Zero uncategorized failures in test scenario pack.
