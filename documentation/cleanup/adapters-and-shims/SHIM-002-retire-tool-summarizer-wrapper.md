# SHIM-002 Retire Tool Summarizer Wrapper

## Goal

Remove `tool_summarizer.py` as an architectural compatibility wrapper so the context launderer is the only canonical tool-result shaping path.

## Why

`tool_summarizer.py` is explicitly documented as a compatibility shim. Keeping it in circulation makes the project look like it still has two summary architectures when one has already won.

## Scope

- find all imports and call sites of `tool_summarizer.py`
- route active usage directly to `context_launderer.py`
- update docs and comments to stop presenting the wrapper as meaningful architecture
- preserve any helper behavior only if it cannot live cleanly inside the canonical launderer service

## Candidate Files

- `margot-backend/app/services/tool_summarizer.py`
- `margot-backend/app/services/context_launderer.py`
- import sites across chat, tasks, and research paths

## Acceptance Criteria

- no active runtime path depends on `tool_summarizer.py`
- the wrapper is deleted or reduced to a trivial compatibility stub with a clear removal deadline
- docs only describe the launderer as canonical

## Guardrail

Do not regress exact-preservation rules for Docs/Slides/Sheets or Deep Research V2 already-processed behavior.

## Status: Complete (2026-03-27)

- Deleted `margot-backend/app/services/tool_summarizer.py` (382 lines)
- Removed dead import and unused assignment from `chat.py`
- Removed `TestBackwardCompatShim` from `test_context_launderer.py`
- Cleaned "migrated from ToolResultSummarizer" comments in `context_launderer.py`
- Updated 7 documentation files to remove tool_summarizer references
- All 35 context_launderer tests pass; zero Python references remain
