# LOBSTER2-005 Test Plan

## Unit tests

- Add trace serializer tests for required keys and redaction behavior.
- Add retention cleanup test for expired trace files.

## Integration tests

- Force a controlled Ralph failure and assert trace artifact path is returned.
- Validate trace replay loader can parse persisted artifacts without schema errors.

## Eval checks

- Pack D seed trace generation must produce at least one usable trace file.

## Exit criteria

- Trace artifact produced for every failed run in staging with tracing enabled.
- No unredacted email/phone/query-token patterns in stored traces.
