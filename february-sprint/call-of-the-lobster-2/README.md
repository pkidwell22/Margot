# Call of the Lobster 2

Mission: close the reliability gap to an OpenClaud-style assistant by making the orchestrator and browser agent share one skill runtime and one self-healing loop.

This sprint is optimized for a < 7 day push (up to 12h/day) and focuses on practical "operational 100%" for supported domains, not theoretical perfection on all websites.

## Definition of Done

We treat this sprint as done when all are true:

1. Supported-domain automation success rate is >= 95% in eval runs.
2. Unknown-domain tasks fail gracefully with explicit blocker reasons (captcha/auth/permission/UI ambiguity) >= 99% of failures.
3. Browser failures can produce candidate skills that are validated and retried automatically.
4. Orchestrator and browser both read from the same skill inventory and selection logic.
5. LinkedIn flow does not regress while Upwork flow reaches production baseline.

## Primary Tracks

- Track A: Unified skill framework (orchestrator + browser).
- Track B: Browser closed-loop self-healing (failure -> candidate skill -> validate -> retry).
- Track C: Deterministic Upwork adapter v1.
- Track D: Evals, gates, rollout, and observability.

## Planning Artifacts

- `LOBSTER2-EXECUTION-PLAN.md` - 6 day schedule and critical path.
- `LOBSTER2-TICKETS.md` - implementation tickets with acceptance criteria.
- `LOBSTER2-EVALS.md` - eval matrix, metrics, and pass/fail gates.
- `LOBSTER2-BORROWED-PATTERNS.md` - mapped borrowable patterns from mcporter/reloaderoo/gogcli into LOBSTER2 execution slices.
- `LOBSTER2-IMPLEMENTATION-CONTRACT.md` - authoritative concrete implementation contract for Claude Code execution.

Autonomy uplift (long-horizon resume, risk governor, bounded recovery, and autonomy-specific gates) is integrated into tickets `001-012` via the implementation contract.
