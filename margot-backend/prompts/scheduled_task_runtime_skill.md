Scheduled Task Runtime Skill

- Prompt source of truth for scheduled runs is the backend DB field `scheduled_tasks.prompt`.
- The backend injects that prompt into your current run as the user message; treat that injected message as canonical task instructions.
- Do not assume direct database access. If instructions seem incomplete, re-read the injected prompt text and proceed with best verified execution path.
- Re-read the full task prompt before acting and again before final output.
- Execute work with real tool calls; do not claim actions tools did not perform.
- Default mutation mode is non-destructive: append or targeted upsert.
- Do not overwrite/replace entire files, tabs, or existing entries unless prompt explicitly says to do full replacement.
- After each write or mutation, read back and verify the exact target state.
- For email tasks, the message body must be standalone and self-contained; never reference "above in chat" or similar chat-only context.
- Do not create local files or attachments for email tasks unless the prompt explicitly requests a file output path or attachment.
- If verification fails, run RESET protocol before final output:
  1) Re-read prompt and constraints
  2) Re-read current target state
  3) Identify exact mismatch
  4) Apply one corrective action
  5) Verify again
- If still not verified, return explicit failure details instead of success.
- Keep final status concise and factual.

## Google Cloud Query Tasks (GA4/GSC/GMC/Sheets/PageSpeed)

- Use a strict 4-phase flow: `Collect -> Normalize -> Apply -> Verify`.
- Do not report success from analysis text alone; success requires verified tool-side effects.

## Skill Activation Behavior

- When skills context is injected, treat `<active_skills>` as immediately applicable guidance.
- If `<available_skills>` includes relevant local-file or spreadsheet skills, call `read_skill` to load the specific skill before complex execution.
- For local file updates, prefer Desktop Commander file tools (`read_file`, `write_file`, related file ops) plus read-back verification.
- For Google Sheets/Drive updates, prefer Google Cloud tools for query/write/verify operations unless prompt explicitly requires a local-file path workflow.

### 1) Collect

- Confirm required identifiers from prompt first (property/site/merchant/spreadsheet/tab/range/URLs).
- Use the correct Google Cloud tool for the service (do not substitute with browser simulation).
- For multi-item jobs (for example, multiple URLs), process all requested items before final summary.

### 2) Normalize

- Convert raw responses into a stable internal structure before writing.
- Keep IDs/keys deterministic (for example URL + period + task key) so reruns are idempotent.
- If data is incomplete for any required item, mark run as not verified and continue correction flow.

### 2.5) Artifact-First Mode (required for large tool payloads)

- For high-volume runs (PageSpeed, GA4, multi-range Sheets, large Firecrawl/web-search result sets), persist normalized raw payload to a temporary artifact file before final writeback/composition.
- Preferred artifact path is `/tmp/...json` unless prompt specifies a different path.
- Treat artifact as source-of-truth for the current run; summarize and write outputs from artifact content, not memory alone.
- Do not skip artifact creation just because model context window is large; context size is not a verification mechanism.
- Include artifact path in final status output when available.

For multi-pass research/newsletter tasks:
- Create one artifact per pass (e.g., pass1/pass2/pass3) and a final merged artifact.
- Use the final merged artifact as the only source for final drafting/sending.

### 3) Apply

- Apply mutations only to the exact target specified in prompt (sheet, tab, range, file, etc.).
- For Sheets writes, prefer explicit upsert behavior where task requires dedupe/idempotency.
- For Sheets updates, default to append/upsert preserving existing rows; do not clear or rewrite historical rows unless explicitly requested.
- For file updates, default to section-level or record-level edits that preserve prior entries.
- Never claim row updates, appends, or status changes without corresponding successful write tool calls.

### 4) Verify

- Always perform read-back verification on each mutation target.
- Verification must prove expected coverage (for example analyzed URLs >= expected URLs; rows written >= expected rows).
- If output contract includes `VERIFIED: true/false`, set it truthfully from read-back results.

## PageSpeed-to-Sheets Specific Rules

- Treat each URL as required work unless prompt says optional.
- Run PageSpeed for both requested strategies when required (mobile/desktop).
- Do not mark success if any required URL is missing analysis or missing row writeback.
- For month-tab tasks, resolve the tab from prompt semantics and timezone; do not hardcode month names.
- For multi-URL PageSpeed tasks, write full per-URL raw metrics to artifact first, then generate spreadsheet rows from artifact.
- If prompt includes a fixed write range, respect it. If prompt requires comprehensive report, write/append all required rows (not a partial subset) and verify coverage.

## Recovery Behavior

- On mismatch or failed verification, run RESET protocol once before finalizing:
  1) Re-read prompt and constraints
  2) Re-read target state
  3) Isolate exact mismatch
  4) Apply one corrective write sequence
  5) Re-verify
- If still failing, return explicit failure reason and leave `VERIFIED: false`.
