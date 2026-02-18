# LOBSTER2-001 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-001-unified-skill-inventory-api`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Add an internal inventory adapter in `skills_manager.py` that can merge static and generated registries into one normalized list.
2. Refactor `skill_registry.py` to expose generated skills through the same normalized schema.
3. Replace direct browser legacy lookups in `browser_control/skills/registry.py` with canonical inventory reads plus compatibility aliases.
4. Update `chat.py` and `skills.py` paths to read from canonical inventory helpers.
5. Add startup and refresh logging with explicit source counts.

## Risk and rollback

- Risk: runtime breakage for legacy browser `.md` skills if normalization rejects fields.
- Risk: generated skills missing metadata keys expected by selector.
- Rollback: keep legacy registry fallback path guarded by `enable_unified_skill_runtime` and revert to existing `SkillRegistry.load_skill` behavior if parity tests fail.
