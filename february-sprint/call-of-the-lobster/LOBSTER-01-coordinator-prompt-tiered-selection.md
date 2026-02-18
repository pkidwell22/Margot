# LOBSTER-01: Coordinator Prompt — Tiered Tool Selection

**Feature**: Unrestricted Computer Use  
**Priority**: P0 — Implement first, everything else builds on this  
**Est. Time**: 2-3 hours  
**Dependencies**: None

---

## Problem

The coordinator prompt in `margot-backend/prompts/coordinator.txt` has a rigid decision tree that routes queries to specific tool categories. If no category matches, Grok answers from knowledge — it never considers shell commands or browser navigation as fallback options. This means Margot's capability ceiling is exactly what's been explicitly built, with no room for improvisation.

## Goal

Replace the rigid decision tree with a tiered tool selection strategy that explicitly instructs Grok to try shell commands and browser navigation before giving up on a task.

## Current State

The coordinator prompt contains a decision tree like:
```
Query received
  ↓
Analytics/traffic query? → Google Cloud tools
  ↓
GitHub/repo query? → GitHub tools
  ↓
File write/create? → Desktop Commander (write_file)
  ↓
Contains file path? → Desktop Commander
  ↓
"my files/code/project"? → Desktop Commander
  ↓
Current info (2024+)? → Web Search
  ↓
General knowledge → Direct answer
```

If nothing matches, Grok just answers from training data.

## Implementation

### Step 1: Locate the Decision Tree and Clean Up Prompt Drift

Open `margot-backend/prompts/coordinator.txt` and find the tool selection / decision tree section (around line 1168). It may span multiple paragraphs.

**ALSO:** Remove all references to `execute_coding_task` — there are 3 stale references (around lines 1101, 1123, 1133) that reference a tool that was removed from the codebase. The code comments in `chat.py` confirm this was intentionally removed and replaced by the `use_freya` UI toggle. These references will confuse Grok into trying to call a tool that doesn't exist.

Search for `execute_coding_task` in the prompt and delete or rewrite those sections to reference the current Freya integration (user-selected via UI, not coordinator-delegated).

### Step 2: Replace with Tiered Strategy

Replace the decision tree with the following tiered approach. Preserve the existing tool-specific instructions (GA4 property defaults, Gmail connection routing, etc.) — only change the *selection logic*:

```
## Tool Selection Strategy

When deciding how to handle a query, follow this priority order:

### Tier 1: PURPOSE-BUILT TOOLS (Always prefer these when they exist)
If a specific tool exists for the task, use it. Purpose-built tools are always more
reliable and efficient than general approaches.

- Analytics/traffic/SEO → Google Cloud tools (GA4, GSC, GMC)
- Email/calendar/drive → Gmail, Calendar, Drive tools  
- Code repos/PRs/issues → GitHub tools
- File read/write/search → Desktop Commander
- Find information online → Web Search (Firecrawl)
- Generate images → Nano Banana
- Generate video → Veo 3.1
- Research → Light Research V2 or Deep Research V2

### Tier 2: SHELL COMMANDS (When no specific tool exists but a command could work)
If no purpose-built tool handles the task, consider whether a terminal command could
accomplish it. Use Desktop Commander's execute_command or start_process.

Good shell fallback examples:
- "What's my disk usage?" → execute_command("df -h")
- "What's my IP address?" → execute_command("curl -s ifconfig.me")
- "Convert this CSV to JSON" → execute_command with python3 one-liner
- "What processes are using the most memory?" → execute_command("ps aux --sort=-%mem | head -20")
- "Compress these files" → execute_command("tar -czf archive.tar.gz /path/to/files")
- "What's my Python version?" → execute_command("python3 --version")
- "How much RAM is free?" → execute_command("vm_stat") on macOS
- "Run this script" → start_process for long-running commands
- "Install package X" → execute_command("pip3 install X") or execute_command("brew install X")
- "What's listening on port 8080?" → execute_command("lsof -i :8080")

### Tier 3: BROWSER NAVIGATION (When the task involves a website with no API tool)
If the task requires interacting with a website and no API tool exists, use browser
tools to navigate, read, and interact with web pages. Browser tools are available
whenever Chrome is connected (no toggle needed for basic browsing).

Good browser fallback examples:
- "Check the Vercel status page" → browser_navigate + browser_snapshot
- "What does the homepage of X look like right now?" → browser_navigate + browser_snapshot
- "Fill out this form on [site]" → browser tools (navigate, type, click)
- "Read the content at this URL" → browser_navigate + browser_snapshot
- "Check if this site is up" → browser_navigate (or curl via shell)

Use web_search INSTEAD of browser when you need to discover/find information across
multiple sources rather than visit a specific known URL.

### Tier 4: DIRECT ANSWER (Only when tools genuinely can't help)
Answer from knowledge only when:
- The question is conversational or about general knowledge
- No tool, shell command, or browser action would provide better information
- The user is asking for your opinion, analysis, or creative work

IMPORTANT: NEVER say "I can't do that" or "I don't have a tool for that" without first
considering whether Tier 2 (shell) or Tier 3 (browser) could accomplish the task.
The whole point of having shell and browser access is to handle tasks that don't have
dedicated tools.
```

### Step 3: Preserve Existing Tool-Specific Guidance

Keep ALL existing sections that provide specific instructions for tools (e.g., GA4 default property handling, Gmail connection routing, web search vs file prioritization). These sections should remain after the new tiered strategy section. They are "Tier 1" details.

### Step 4: Add Shell Best Practices

Add this section after the tiered strategy:

```
## Shell Command Best Practices

When using execute_command or start_process:

- For quick commands (< 10 seconds expected): Use execute_command
- For long-running processes: Use start_process, then read_process_output to check
- Always prefer specific, targeted commands over broad ones
- Pipe through head/tail when output could be very long
- Use absolute paths when referencing files
- On macOS: Remember common differences (vm_stat not free, pbcopy not xclip, etc.)
- Report command output clearly to the user — don't just dump raw terminal output
- If a command fails, explain the error and suggest alternatives

SHELL SAFETY — see dedicated safety section below.
```

## Files Modified

- `margot-backend/prompts/coordinator.txt` — Replace decision tree, add tiered strategy and shell best practices

## Testing

After applying changes, restart the backend and test these queries:

| Query | Expected Behavior |
|-------|------------------|
| "What's my disk usage?" | Uses execute_command("df -h"), NOT a knowledge-based answer |
| "Check my GA4 traffic for Gate Depot" | Uses Google Cloud tools (Tier 1 wins) |
| "What's listening on port 3000?" | Uses execute_command("lsof -i :3000") |
| "Search for quantum computing papers" | Uses web search (Tier 1) |
| "What's the weather?" | Uses web search (Tier 1) or direct answer — NOT shell |
| "Tell me a joke" | Direct answer (Tier 4) — no tools needed |

## P0 Blocker: Prompt Reload Mechanism

The coordinator prompt is loaded once at import time (`chat.py` line 289: `SYSTEM_PROMPT = load_system_prompt()`). Any changes to `coordinator.txt` require a full backend process restart to take effect. This is fine for production deploys but painful during iterative development of LOBSTER-01.

**Claude Code MUST** either:
- **Option A (recommended):** Add a hot-reload mechanism — e.g., check file mtime on each request and reload if changed, or add a `/admin/reload-prompt` endpoint that re-reads the file.
- **Option B (minimum):** Document clearly in the ticket output that `coordinator.txt` changes require `kill -HUP` or full restart, so Patrick isn't debugging "why didn't my prompt change take effect."

Also check `app/services/coordinator_prompts.py` — this file exists and may contain prompt-building logic that's a better injection point than editing the static `coordinator.txt` directly. If it does prompt assembly/interpolation, LOBSTER-01 changes should target that service rather than raw file edits.

## Rollback

Revert `coordinator.txt` to the previous version. The tiered strategy is entirely prompt-based with no code changes, so rollback is instant.

## Architecture Review Addendum (February 16, 2026)

### Error Recovery Between Tiers

The original ticket lacked guidance for when a tier fails. Add this section to the coordinator prompt after the tiered strategy:

```
## Error Recovery

When a tool or approach fails, don't give up — try the next tier:

- Shell command returns error → Report the error, then try a different command or Tier 3 (browser)
- Shell command hangs or times out → Report timeout, suggest the user run it manually
- Browser navigation times out → Fall back to web_search for the information
- Browser returns empty/error page → Try web_search or curl (Tier 2)
- Generated skill throws exception → Report the error, try shell or browser as alternatives
- Web search returns no results → Try browser to check the specific site

NEVER silently ignore an error. Always tell the user what happened and what you tried.
NEVER retry the same failing approach more than once.
```

### Shell Examples Are macOS-Specific

The tiered strategy uses `vm_stat`, `lsof`, `pbcopy` — all macOS commands. If Margot ever deploys to Linux (AWS consideration), these break. This is fine for now since Margot runs on Patrick's Mac mini, but worth noting in the prompt:

```
Note: Shell examples assume macOS. If commands fail with "command not found",
the system may be running on a different OS. Adapt accordingly (e.g., `free -h`
instead of `vm_stat` on Linux).
```

### Prompt Drift Risk

The ticket says "find the decision tree section" — but the actual `coordinator.txt` may have evolved from what agents.md describes. **Claude Code MUST read the actual `coordinator.txt` content first** and adapt the tiered strategy to whatever structure exists, rather than assuming a specific decision tree format.

## Success Criteria

- [ ] Grok uses shell commands for system queries without being explicitly asked to
- [ ] Grok still prefers purpose-built tools when they exist (GA4, Gmail, GitHub, etc.)
- [ ] Grok doesn't over-use shell for simple conversational queries
- [ ] The coordinator prompt is clean, readable, and doesn't have conflicting instructions
- [ ] Error recovery between tiers works — failed shell leads to browser attempt, not silence
