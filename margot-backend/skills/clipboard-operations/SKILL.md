---
name: clipboard-operations
description: Copy, paste, cut, and select-all operations in the browser including text selection, rich text handling, and cross-field data transfer
homepage:
primary_env:
requires:
  env: []
  bins: []
  any_bins: []
  os: []
  connections: []
install: []
agent_types: [browser]
triggers:
  - copy text
  - paste
  - clipboard
  - select all
  - copy and paste
  - cut and paste
domains: []
url_patterns: []
tags:
  - clipboard
  - copy
  - paste
  - select
  - text-selection
max_context_tokens: 900
allowed_tools:
  - browser_press_key
  - browser_click
  - browser_type
  - browser_snapshot
  - browser_take_screenshot
force_inject: false
available_only: false
slash_commands:
  - clipboard-operations

---

# Clipboard Operations

## Keyboard Shortcuts

The primary method for clipboard operations in browser automation:

| Operation | macOS | Windows/Linux |
|-----------|-------|--------------|
| Select All | Cmd+A | Ctrl+A |
| Copy | Cmd+C | Ctrl+C |
| Cut | Cmd+X | Ctrl+X |
| Paste | Cmd+V | Ctrl+V |
| Undo | Cmd+Z | Ctrl+Z |

Use `browser_press_key` with the appropriate key combination.

## Common Operations

### Copy Text from a Field
1. Click the input/textarea to focus it
2. Select All (Cmd/Ctrl+A) to select the entire field content
3. Copy (Cmd/Ctrl+C) to copy to clipboard
4. The text is now on the clipboard for pasting elsewhere

### Paste Text into a Field
1. Click the target input/textarea to focus it
2. Optionally Select All first to replace existing content
3. Paste (Cmd/Ctrl+V) to insert clipboard content
4. Verify the field shows the expected text

### Replace Field Content
1. Click the field to focus it
2. Select All (Cmd/Ctrl+A)
3. Type the new text — selected text is automatically replaced
4. This is often simpler than copy-paste when you already know the new value

### Copy Text from the Page (Non-Editable)
Copying non-editable text (paragraphs, headings, labels) is tricky in automation:
- The accessibility tree or snapshot already contains the text — often you can just read it directly from the snapshot rather than copying via clipboard
- If you must use the clipboard: try triple-clicking to select a paragraph, then Cmd/Ctrl+C
- Text selection on non-editable elements is less reliable than on input fields

### Transfer Data Between Fields
1. Click the source field, Select All, Copy
2. Click the destination field, Select All (if replacing), Paste
3. Verify the destination field has the correct content

## Text Selection Patterns

### Select All in a Field
- Click the field to focus it, then Cmd/Ctrl+A
- Selects everything in that specific field, not the whole page

### Select All on the Page
- Click somewhere in the page body (not in a field), then Cmd/Ctrl+A
- Selects all visible text on the page — rarely useful for automation

### Partial Text Selection
- Double-click a word to select just that word
- Triple-click to select an entire paragraph or line
- Shift+Arrow keys to extend selection character by character
- Shift+Cmd/Ctrl+Arrow to extend selection word by word
- Partial selection is fragile in automation — prefer reading from the snapshot when possible

## Rich Text vs Plain Text

### Plain Text Fields (input, textarea)
- Copy and paste work straightforwardly
- Pasted content is always plain text

### Rich Text Editors (TinyMCE, CKEditor, Slate, Prosemirror, Quill)
- Copy preserves formatting (bold, links, lists)
- Paste may insert rich content or be filtered to plain text depending on the editor
- Some rich text editors intercept keyboard shortcuts — Cmd/Ctrl+V may not work as expected
- Rich text editors often have their own toolbar paste button as a fallback

### Code Editors (CodeMirror, Monaco/VS Code, Ace)
- These handle text input specially — `browser_type` may not work correctly
- Try Cmd/Ctrl+A then typing to replace content
- Some code editors require focusing a hidden textarea element first

## When to Use Clipboard vs Direct Typing

### Use Direct Typing (`browser_type`)
- When entering new content into an empty field
- When the content is short and known in advance
- When you don't need to preserve content from another source

### Use Clipboard (Copy/Paste)
- When transferring content between fields on the same page
- When pasting content from a rich text source that needs formatting
- When the field is in a special editor that doesn't respond well to direct typing
- When replacing content that you need to preserve first (cut)

### Use Snapshot Reading (No Clipboard Needed)
- When you just need to read text from the page — don't copy it, read the snapshot
- When extracting data for reporting or decision-making
- This is almost always preferable to clipboard-based reading

## Gotchas

- **Clipboard permissions**: Browsers restrict clipboard access — automated paste may be blocked by browser security settings
- **Rich text paste behavior**: Pasting into rich text editors may trigger a "Paste as plain text" dialog or strip formatting unexpectedly
- **Clipboard not shared across tabs**: In some browser configurations, the clipboard is shared across all tabs; in others, it may not behave as expected
- **Empty clipboard**: If Copy fails silently, Paste will insert nothing or the previous clipboard content — always verify after pasting
- **Contenteditable divs**: Many modern text areas are `<div contenteditable>` rather than `<textarea>` — they handle input events differently
- **Code editors**: Monaco (VS Code web), CodeMirror, and Ace editors have their own input handling — standard type/paste may not work

## Tips

- When you need to read text from the page, prefer reading the snapshot over copy-to-clipboard — it's simpler and more reliable
- For replacing field content, Select All + Type is usually simpler than Select All + Delete + Type
- If paste doesn't seem to work in a rich text editor, look for a paste button in the editor's toolbar
- Verify pasted content by taking a snapshot after the paste — don't assume it worked
