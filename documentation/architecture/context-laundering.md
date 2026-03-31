# Context Laundering

## Purpose

Context laundering is a canonical tool result preprocessing service that standardizes how large tool outputs are processed before LLM context injection. It replaces ad-hoc summarization, truncation, and raw-pass patterns with a single policy-driven entry point that runs across all execution contexts.

## Canonical Files

### Core Service

- `margot-backend/app/services/context_launderer.py` — `ContextLaunderer` singleton: `process_for_llm()`, `mark_as_processed()`, per-tool thresholds, LLM summarization, metrics

### Configuration

- `margot-backend/app/config.py` (lines 209–213) — global and per-source enable/disable flags

### Observability

- `margot-backend/app/routers/admin.py` — `GET /admin/launderer-stats` endpoint

### Tests

- `margot-backend/tests/test_context_launderer.py` — 40+ test methods covering all modes and edge cases

## Integration Points

The launderer runs in six execution contexts, each calling `process_for_llm()` after tool execution and before adding the tool result message to the LLM context:

| Context | File | `source_context` | `max_output_chars` |
|---------|------|-------------------|-------------------|
| Streaming chat | `app/routers/chat.py` | `"coordinator"` | per-tool default |
| Non-streaming chat | `app/routers/chat.py` | `"coordinator"` | per-tool default |
| Scheduled tasks | `app/workers/task_executor.py` | `"task_executor"` | 10,000 |
| Deep Research V1 | `app/services/deep_research/base_subagent.py` | `"deep_research"` | per-tool default |
| Deep Research V2 (main) | `app/services/deep_research_v2/researcher_agent.py` | `"deep_research_v2"` | 15,000 |
| Deep Research V2 (xref) | `app/services/deep_research_v2/researcher_agent.py` | `"deep_research_v2"` | 10,000 |

## Processing Modes

`process_for_llm()` returns a `LaunderedResult` with one of four processing modes:

| Mode | When | Strategy |
|------|------|----------|
| **RAW** | small result, preserve_exact, or laundering disabled | `preserve_exact`, `under_threshold`, or `disabled` |
| **SUMMARY** | large result successfully summarized | `llm_summary` or `structured_search_extract` |
| **TRUNCATED** | LLM summarization failed, hard-capped | `fallback_truncate` |
| **ALREADY_PROCESSED** | pre-compressed payload (Deep Research V2) | `already_processed` |

## Processing Decision Tree

```
1. preserve_exact bypass?
   └─ Tool starts with: gcloud_docs_, gcloud_slides_, gcloud_sheets_, docs_, slides_, sheets_
   └─ → RAW (exact structure needed for edits)

2. Already-processed marker?
   └─ raw_result dict has __cl_processed__ = True
   └─ → ALREADY_PROCESSED (strip marker, skip re-summarization)

3. Kill switches?
   └─ Global: settings.context_launderer_enabled
   └─ Per-source: coordinator, task_executor, research flags
   └─ If disabled → RAW (or TRUNCATED if over max_output_chars)

4. Under threshold?
   └─ Serialized result length <= per-tool character threshold
   └─ → RAW (pass through unchanged)

5. Over threshold → summarize
   ├─ search_web → structured extraction (top 5 results, no LLM call)
   └─ all others → LLM summarization (pre-truncated to 20K chars)
      └─ On LLM failure → TRUNCATED (fallback to max_output_chars or 5000)
```

## Per-Tool Thresholds

| Tool Pattern | Threshold | Notes |
|-------------|-----------|-------|
| `gcloud_docs_*`, `docs_*` | 999999 | preserve exact |
| `gcloud_slides_*`, `slides_*` | 999999 | preserve exact |
| `gcloud_sheets_*`, `sheets_*` | 999999 | preserve exact |
| `gcloud_gmail_get_thread`, `gmail_get_thread` | 15,000 | threads can be large |
| `gcloud_gmail_get_message`, `gmail_get_message` | 12,000 | |
| `gcloud_gmail_search_messages`, `gmail_search_messages` | 10,000 | |
| `gcloud_gmail_list_messages`, `gmail_list_messages` | 10,000 | |
| `gcloud_run_ga4_report`, `run_ga4_report` | 10,000 | analytics data |
| `search_web` | 5,000 | structured extraction, no LLM |
| `read_file`, `file_read` | 5,000 | |
| `github_search_repos` | 5,000 | |
| `gcloud_drive_search_files`, `drive_search_files` | 3,000 | |
| all others | 5,000 | default |

## Exact-Preservation Rules

Google Workspace tools bypass all summarization because the coordinator needs exact structure for edit-critical context:

- **Docs**: block boundaries, paragraph IDs, heading structure
- **Slides**: element references, layout structure
- **Sheets**: cell values, table structure, formulas

Detection: tool name starts with `gcloud_docs_`, `gcloud_slides_`, `gcloud_sheets_`, `docs_`, `slides_`, or `sheets_`.

## LLM Summarization

When a result exceeds its threshold and is not preserved-exact:

- tool-specific prompt templates guide the summary (search results, GA4 reports, files, email, drive, GitHub, default)
- model: `settings.fast_model` (e.g., `gpt-4o-mini`) via OpenRouter
- temperature: 0.3, max_tokens: 500
- pre-truncation: input capped at 20K chars before LLM call
- email summaries explicitly preserve all URLs and Upwork links
- `search_web` uses structured extraction (titles, domains, snippets from top 5) without an LLM call

If LLM summarization fails, falls back to hard truncation at `max_output_chars` or 5000 chars, with error recorded in the result.

## Deep Research V2 Pre-Compression

Deep Research V2 workers pre-compress search results before the launderer sees them:

1. raw search results arrive from web_search, pubmed, arxiv tools
2. worker compresses via `compress_web_results_batch()` (70–85% size reduction)
3. result marked with `__cl_processed__ = True` via `mark_as_processed()`
4. launderer detects the marker → returns `ALREADY_PROCESSED` mode, skips re-summarization
5. marker stripped from output (not leaked to model)

This avoids double-compression (worker + LLM) while maintaining token budget discipline.

## Configuration

```python
context_launderer_enabled: bool = True              # global kill switch
context_launderer_coordinator_enabled: bool = True   # streaming + non-streaming chat
context_launderer_task_executor_enabled: bool = True  # scheduled tasks
context_launderer_research_enabled: bool = True       # Deep Research V1 + V2
```

All flags in `margot-backend/app/config.py`. Per-source flags allow selective disabling for testing or tuning without affecting other contexts.

## Observability

### Admin Endpoint

`GET /admin/launderer-stats` returns process-lifetime metrics:

- `total_processed`: total tool results processed
- `mode_distribution`: counts per mode (raw, summary, truncated, already_processed)
- `total_original_chars` / `total_laundered_chars`: aggregate size metrics
- `helper_model_failures`: LLM summarization failure count
- `total_laundering_ms` / `avg_laundering_ms`: timing
- `config`: current enable/disable state

### Per-Request Logging

Each result logs: tool name, source context, mode, strategy, elapsed time, size delta, bytes saved.

### Trace Integration

In streaming chat, if a tool result was summarized, trace metadata is updated via `update_trace_summarizer_fields()` with processing mode, strategy, and size delta.

## Important Invariants

- laundering reduces reinjected tool payload size but does not affect raw evidence — original outputs are preserved for verification and logging in trace data
- Google Docs, Slides, and Sheets payloads stay exact so the coordinator can perform structure-aware follow-up edits
- Deep Research V2 may pre-compress payloads upstream and mark them as already processed
- the launderer never raises exceptions to callers — all failures produce a valid `LaunderedResult` (either TRUNCATED or RAW)
- the singleton is initialized lazily via `get_context_launderer()` and accumulates metrics for the process lifetime

## Gotchas

- changing per-tool thresholds in `context_launderer.py` requires backend restart (not hot-reloaded)
- the `fast_model` used for summarization is configured globally, not per-context — all contexts share the same summarization model
- pre-truncation to 20K chars before LLM call means very large results lose tail content even before summarization
- `max_output_chars` is a hard ceiling applied after all processing, not a target for summarization
- email summarization prompts explicitly require URL preservation — if the prompt is modified, Upwork link extraction may break
- the `__cl_processed__` marker is checked by dict key, not by content — a non-dict result cannot be marked as already-processed
- process-lifetime metrics reset on backend restart (in-memory accumulation only)

## Active vs Compatibility

### Active

- `margot-backend/app/services/context_launderer.py`
- `process_for_llm()` integration in `chat.py`, `task_executor.py`, `researcher_agent.py`
- `GET /admin/launderer-stats`
- per-source config flags

### Legacy

- `margot-backend/app/services/deep_research/base_subagent.py` integration (Deep Research V1) — still active but the research path itself is legacy
