# LOBSTER2 Borrowed Patterns (mcporter / reloaderoo / gogcli)

Purpose: convert external pattern research into concrete implementation guidance for this sprint without changing LOBSTER2 scope.

Note: final locked implementation decisions are captured in `LOBSTER2-IMPLEMENTATION-CONTRACT.md`.

## Source Repos and Why They Matter

- `mcporter`: strong patterns for layered runtime config, MCP server lifecycle management, typed tool ergonomics, and resilient connection handling.
- `reloaderoo`: strong proxy/process-restart architecture and capability re-notification after server restart.
- `gogcli`: strong auth/account routing model, explicit scope boundaries, keyring abstraction, and robust watch/retry operational behavior.

## Pattern-to-Ticket Mapping

### LOBSTER2-001 / 002 / 003 (Unified skill runtime + shared selection + policy)

Borrow from `mcporter`:
- Layered config resolution (`repo -> user -> defaults`) with deterministic precedence.
- Runtime identity and origin metadata for each loaded skill source.
- Typed invocation wrappers to validate required args before execution.

Apply in Margot:
- Add a shared `skill_runtime_config` loader used by both coordinator and browser skill paths.
- Include source metadata in skill inventory payload (`source_type`, `source_path`, `resolved_via`).
- Add a pre-execution validator in shared selector/runtime path to fail fast on malformed skill invocation.

Acceptance impact:
- Improves cross-agent parity and removes hidden selection drift from config variance.
- Produces auditable policy failures with consistent, machine-usable payloads.

### LOBSTER2-004 / 005 / 006 / 007 (Failure taxonomy + traces + candidate generation + shadow replay)

Borrow from `mcporter` + `reloaderoo`:
- Connection/process failure classification into resettable vs terminal classes.
- Process-manager-style restart budget and backoff state machine.
- Explicit capability refresh after restart/reconnect to avoid stale tool metadata.

Apply in Margot:
- Extend taxonomy with operational dimensions:
  - `failure_origin`: `site_ui | browser_tool | skill_runtime | transport | policy`
  - `retry_class`: `no_retry | bounded_retry | reconnect_then_retry`
- Persist trace envelope with restart/reconnect attempts and outcomes.
- In shadow replay, permit one controlled reconnect path before final candidate rejection.

Acceptance impact:
- Better separation between website blockers and runtime transport failures.
- Higher quality candidate-skill decisions (fewer false negatives caused by transient runtime failures).

### LOBSTER2-008 / 009 (Upwork adapter + recovery orchestrator)

Borrow from `reloaderoo`:
- Orchestrator-visible control actions (restart/reload semantics) as first-class operations.
- Guarded restart policy (max attempts + cooldown + health check gate).

Apply in Margot:
- Add a recovery action matrix for Upwork and unknown domains:
  1. UI-level retry
  2. selector fallback retry
  3. session/transport reconnect
  4. fail with explicit blocker
- Integrate retry budget counters into orchestrator result payload for eval harness consumption.

Acceptance impact:
- End-to-end recovery loop becomes deterministic and measurable.

### LOBSTER2-010 / 011 / 012 (Evals + gates + rollout)

Borrow from `gogcli`:
- Explicit retry constants and backoff policy encoded in one place.
- Account/scope-aware routing with clear mismatch diagnostics.
- Watch pipeline discipline: state tracking, dedupe, and reconciliation.

Apply in Margot:
- Define centralized reliability constants for browser/recovery retries and evaluation thresholds.
- Add scope-style diagnostics for skill/runtime capability mismatches (policy and tool availability).
- Extend telemetry dimensions to include:
  - retry outcome (`recovered`, `exhausted`, `not_applicable`)
  - reconnect attempts
  - capability mismatch category

Acceptance impact:
- CI gates evaluate the same invariants that production telemetry exposes.
- Runbook diagnosis becomes faster and more deterministic.

## Immediate Implementation Slices (Recommended)

### Slice A (start now): Runtime parity foundation

Targets: LOBSTER2-001, 002, 003

- Implement shared runtime config loader + source metadata.
- Route coordinator and browser skill inventory through the same normalized payload.
- Add invocation argument validation with policy-friendly error schema.

Done when:
- Cross-agent same-input selection parity test passes.
- Out-of-policy/malformed invocation emits deterministic error payload.

### Slice B: Recovery mechanics hardening

Targets: LOBSTER2-004, 005, 009

- Add retry-class and failure-origin fields to taxonomy payload.
- Add bounded reconnect/restart state machine in orchestrator recovery path.
- Capture reconnect attempts in trace artifacts.

Done when:
- Transport/runtime failures are no longer conflated with site blockers.
- Trace replay reproduces recovery path decisions.

### Slice C: Reliability gates and rollout signal quality

Targets: LOBSTER2-010, 011, 012

- Centralize retry/backoff constants for eval and runtime.
- Add capability mismatch diagnostics to eval report and telemetry.
- Update runbook with retry-class-specific operator actions.

Done when:
- CI gate output and production telemetry use the same reliability vocabulary.

## Guardrails

- Do not copy external code directly without explicit license verification.
- Borrow architecture and operational patterns; implement in Margot-native modules.
- Keep feature flags default-off for new recovery behavior until eval thresholds pass.
