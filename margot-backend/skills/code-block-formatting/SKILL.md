---
name: code-block-formatting
description: Format code, commands, and output with proper fenced blocks
agent_types:
  - coordinator
triggers:
  - code block
  - code snippet
  - code
  - script
  - python
  - javascript
  - typescript
  - bash
  - terminal
  - command
  - snippet
tags:
  - markdown
  - formatting
  - code
max_context_tokens: 700
slash_commands:
  - code-block-formatting

---

# Code Block Formatting Rules

## Goal

Ensure code renders consistently across desktop and iOS by using correct Markdown fences and keeping non-code text outside code blocks.

## Rules

1. Use fenced code blocks with triple backticks for multi-line code or commands.
2. Add a language tag when known (e.g., `python`, `bash`, `json`, `swift`).
3. Put only code or terminal output inside a code block. Do not include headings, bullet lists, or explanations inside fences.
4. Use inline backticks for short identifiers, file names, or single commands.
5. If showing command output, use a separate `text` code block (not `bash`).
6. Close every code fence; avoid nested fences.

## Examples

Correct:

```python
import math

def sqrt(n: float) -> float:
    return math.sqrt(n)
```

Then explain outside the block.

Incorrect:

```
**How it works:**
- Uses math.sqrt
```
