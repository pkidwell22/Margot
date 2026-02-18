# Claude Code Execution Prompt — LOBSTER2-001

Use this exact prompt with Claude Code for deterministic implementation.

```text
You are implementing LOBSTER2-001 in Margot backend.

Read these files first and treat them as authoritative (in this order):
1) margot/february-sprint/call-of-the-lobster-2/LOBSTER2-IMPLEMENTATION-CONTRACT.md
   - Section "LOBSTER2-001 Unified Skill Inventory API"
   - Section "8) Autonomy Uplift Integrated Into Existing LOBSTER2 Tickets"
2) margot/february-sprint/call-of-the-lobster-2/tickets/LOBSTER2-001/README.md
3) margot/february-sprint/call-of-the-lobster-2/tickets/LOBSTER2-001/IMPLEMENTATION.md
4) margot/february-sprint/call-of-the-lobster-2/tickets/LOBSTER2-001/TEST-PLAN.md

Goal:
Implement a canonical skill inventory adapter that merges static skills, generated skills, and browser legacy aliases while keeping backward compatibility.

Hard constraints:
- Do NOT change ticket scope into 002/003 behavior changes.
- Backward compatibility is mandatory.
- Keep new behavior behind `enable_unified_skill_runtime` default false.
- Do not remove existing fields from existing API responses.
- Additive-only contract changes.

Required code changes:

1) Config flag
- File: margot-backend/app/config.py
- Add setting exactly:
  - `enable_unified_skill_runtime: bool = False`

2) New canonical adapter module
- Create file: margot-backend/app/services/skill_inventory.py
- Implement exactly these functions:
  - `list_canonical_skills(include_legacy_aliases: bool = True) -> list[dict]`
  - `get_canonical_skill(name: str) -> Optional[dict]`
  - `refresh_canonical_inventory() -> dict`

- Canonical item schema (all fields required on every item, defaulting to empty values when unknown):
  - `name` (str)
  - `description` (str)
  - `source` (`static_skill|generated_skill|browser_legacy_alias`)
  - `source_type` (`static|generated|legacy_alias`)
  - `source_path` (str)
  - `resolved_via` (`skills_manager|skill_registry|browser_registry_alias`)
  - `agent_types` (list[str])
  - `allowed_tools` (list[str])
  - `tags` (list[str])
  - `domains` (list[str])
  - `url_patterns` (list[str])
  - `max_context_tokens` (int)
  - `inventory_version` (int)
  - `inventory_hash` (str)

- Data sources:
  - Static: `app/services/skills_manager.py` (`get_skills_manager().list_skills()`)
  - Generated: `app/services/skill_registry.py` (`list_all()`)
  - Legacy aliases from browser markdown registry names:
    - `linkedin_jobs -> linkedin-jobs`
    - `linkedin_apply -> linkedin-apply`
    - `google_sheets -> google-drive-sheets`

- Canonical naming rules:
  - Static/generate names stay as-is.
  - Alias entries must expose legacy alias as `name` and point to canonical skill via metadata fields:
    - include `alias_target` in item dict (additive field allowed)

- Inventory metadata rules:
  - `inventory_version`: integer, increment when `refresh_canonical_inventory()` is called.
  - `inventory_hash`: deterministic SHA-256 hash over sorted canonical records (exclude volatile fields like timestamps).

- Telemetry/logging:
  - On refresh, log single structured event line containing:
    - `event=skills.inventory.refreshed`
    - counts by source (`static`, `generated`, `legacy_alias`)
    - `inventory_version`
    - `inventory_hash`

3) Generated skills registry helper
- File: margot-backend/app/services/skill_registry.py
- Add additive helper function (do not break existing API):
  - `list_generated_canonical_skills() -> List[dict]`
- This helper returns generated skills in canonical schema-compatible shape used by `skill_inventory.py`.

4) Browser legacy registry delegation
- File: margot-backend/app/services/browser_control/skills/registry.py
- When `settings.enable_unified_skill_runtime == True`:
  - `list_skills()` and `get_skill_directory()` must read from `skill_inventory.list_canonical_skills(include_legacy_aliases=True)` filtered to browser-relevant entries.
  - `skill_exists()` must resolve canonical + alias names via adapter.
  - `load_skill()` must resolve aliases and load canonical static skill content via `SkillsManager`.
  - If canonical lookup fails, preserve existing legacy markdown fallback behavior.
- When flag is false, preserve existing behavior exactly.

5) Skills API route integration
- File: margot-backend/app/routers/skills.py
- `GET /skills`:
  - If `enable_unified_skill_runtime` is true, source list from `skill_inventory.list_canonical_skills()`.
  - Keep existing response shape backward compatible.
  - Add optional additive fields in `SkillSummary` model:
    - `source`, `source_type`, `source_path`, `resolved_via`, `inventory_version`, `inventory_hash`
- `POST /skills/refresh`:
  - If flag true, call `refresh_canonical_inventory()` and return canonical counts in response metadata.
  - If flag false, preserve current `refresh_skills()` path.

6) Chat path integration (minimal, additive)
- File: margot-backend/app/routers/chat.py
- In skill preparation path, when `enable_unified_skill_runtime` is true:
  - call `list_canonical_skills(include_legacy_aliases=False)` once per request for inventory metadata.
  - emit debug log with `inventory_version` + `inventory_hash` used for this request.
- Do NOT alter selection scoring logic in this ticket.

7) Tests (required)
- Update/create tests:
  - `margot-backend/tests/test_skills_manager.py`
    - canonical item schema assertions including `inventory_version` and `inventory_hash`
  - `margot-backend/tests/test_skills_api.py`
    - `/skills` returns canonical source fields when flag enabled
    - generated skills appear in canonical inventory list
  - `margot-backend/tests/integration/test_skills_integration.py`
    - coordinator and browser inventory parity for shared skills
    - legacy compatibility case with `enable_skills_v2=false` and `enable_unified_skill_runtime=false`
    - alias resolution check (`linkedin_jobs` resolves to `linkedin-jobs`)

8) Safety checks
- Do not edit unrelated modules.
- Do not remove old keys from any response payload.
- If uncertain between two behaviors, choose deterministic stop + explicit log message.

Validation commands (run exactly):
1) cd margot-backend
2) ./venv/bin/pytest tests/test_skills_manager.py tests/test_skills_api.py tests/integration/test_skills_integration.py -q

Completion criteria:
- All tests above pass.
- No regressions in legacy browser skill loading when feature flag is false.
- Canonical inventory includes static + generated + alias entries with deterministic version/hash.

Final response format:
1) Files changed
2) What was implemented per requirement number (1-8)
3) Test command output summary
4) Any follow-up risks (max 3 bullet points)
```
