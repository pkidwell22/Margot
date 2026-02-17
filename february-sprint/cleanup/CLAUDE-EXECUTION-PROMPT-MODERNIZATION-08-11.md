# Claude Execution Prompt: CLEANUP-08 -> CLEANUP-11

Copy/paste this prompt into Claude Code exactly.

```text
You are implementing one modernization cleanup ticket in Margot.

Primary references (read first):
1) february-sprint/cleanup/README.md
2) february-sprint/cleanup/CLEANUP-08-modernization-quick-wins-warnings-hygiene.md
3) february-sprint/cleanup/CLEANUP-09-pydantic-v2-config-modernization.md
4) february-sprint/cleanup/CLEANUP-10-google-genai-sdk-migration.md
5) february-sprint/cleanup/CLEANUP-11-python-runtime-upgrade-3-11.md

Ticket to execute NOW: <TICKET_ID>
Allowed values: CLEANUP-08, CLEANUP-09, CLEANUP-10, CLEANUP-11

Hard rules (must follow):
- Execute tickets in strict order only: 08 -> 09 -> 10 -> 11.
- If <TICKET_ID> is out of order, STOP and report BLOCKED.
- Make only in-scope edits for <TICKET_ID>.
- If a required fix would force out-of-scope edits, STOP and report BLOCKED with exact file + reason.
- Do not add warning suppression as a fix (`warnings.filterwarnings`, pytest warning ignores, `-W` tricks).
- Do not change API contracts unless explicitly required by ticket text.
- Do not reintroduce legacy iOS path references (`Margot/`); use `IOS-APP/` only.
- No feature expansion or opportunistic refactors.

Fail-fast gating:
1) Read ticket scope and produce an "Allowed File List" before editing.
2) If you need to touch any file outside that list, STOP and ask for approval first.
3) If verification fails, fix only ticket-scoped causes; otherwise STOP with BLOCKED.

Per-ticket allowed file scope:

For CLEANUP-08:
- app/routers/conversations.py
- tests/test_chat_integration.py
- february-sprint/cleanup/KNOWN-TEST-FAILURES.md (or dedicated modernization note if explicitly needed)

For CLEANUP-09:
- app/models/conversation.py
- app/models/coding_practice.py
- app/models/google_cloud.py
- app/services/deep_research_v2/knowledge_sources/base.py

For CLEANUP-10:
- app/services/image_service.py
- tests/test_image_service.py
- tests/test_image_api.py
- tests/test_image_upload_nanobana.py
- requirements.txt (only for SDK dependency cleanup)
Non-target for CLEANUP-10 (do not edit):
- app/services/video_service.py

For CLEANUP-11:
- app/main.py
- app/mcp/google_cloud_mcp_server.py
- backend runtime/version docs directly related to Python version and startup commands
- environment setup files directly required for Python 3.11 runtime alignment

Execution steps:
1) Print the Allowed File List you will touch.
2) Implement minimal diff for <TICKET_ID> only.
3) Run verification commands required by the selected ticket.
4) Report results with: pass/fail, warnings delta, changed files, and any blocked items.

Verification commands by ticket:

CLEANUP-08
cd margot-backend
./venv/bin/python -m pytest tests/test_chat_integration.py -q
./venv/bin/python -m pytest tests/ -q --tb=short --ignore=tests/e2e --ignore=tests/integration

CLEANUP-09
cd margot-backend
./venv/bin/python -m pytest tests/test_conversation_service.py tests/test_coding_rag.py tests/test_chat_integration.py -q
./venv/bin/python -m pytest tests/ -q --tb=short --ignore=tests/e2e --ignore=tests/integration

CLEANUP-10
cd margot-backend
./venv/bin/python -m pytest tests/test_image_service.py tests/test_image_api.py tests/test_image_upload_nanobana.py -q
./venv/bin/python -m pytest tests/test_chat_integration.py -q
./venv/bin/python -m pytest tests/ -q --tb=short --ignore=tests/e2e --ignore=tests/integration

CLEANUP-11
cd margot-backend
python3.11 -V
rm -rf venv
python3.11 -m venv venv
./venv/bin/python -V
./venv/bin/python -m pip install -r requirements.txt
./venv/bin/python -c "from app.main import app; print('import ok')"
./venv/bin/python -m pytest tests/ -q --tb=short --ignore=tests/e2e --ignore=tests/integration

Final report format (required):
- Ticket: <TICKET_ID>
- Status: PASS | BLOCKED
- Files changed: <list>
- Verification summary: <commands + key results>
- Warnings summary: <what was removed, what remains>
- Out-of-scope attempts prevented: <none or list>
- Next ticket (if PASS): <next in sequence>

If blocked, do not continue to next ticket.
```
