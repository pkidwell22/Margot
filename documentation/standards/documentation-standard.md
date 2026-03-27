# Documentation Standard

## Purpose

Keep project documentation current, lightweight, and useful for engineering decisions.

## Rules

- document active architecture first
- explicitly label legacy, compatibility, deprecated, or transitional paths
- prefer canonical file references over broad vague descriptions
- include operational gotchas when behavior depends on caching, startup order, or reload limitations
- update docs when architectural intent changes, not weeks later

## Recommended Section Pattern

Each substantive doc should try to answer:

1. what this subsystem does
2. which files are canonical
3. what paths are active
4. what paths are legacy or compatibility-only
5. what invariants and gotchas matter during changes

## Writing Style

- high signal over exhaustive history
- concrete over aspirational
- short sections with file references
- avoid pretending deprecated systems are still first-class

## Required Labels

Use these labels where helpful:

- `Canonical`
- `Active`
- `Compatibility`
- `Legacy`
- `Gotcha`
- `Invariant`

## Change Policy

- root `agents.md` and `README.md` stay as high-level project entry docs
- detailed engineering docs belong under `documentation/`
- sprint planning artifacts belong in sprint directories, not mixed into architecture docs
