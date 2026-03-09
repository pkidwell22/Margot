---
name: drag-and-drop
description: Performing drag-and-drop interactions including kanban boards, file drops, sliders, sortable lists, and reorderable elements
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
  - drag and drop
  - move card
  - kanban
  - reorder list
  - drag item
  - slider
  - sortable
domains: []
url_patterns: []
tags:
  - drag
  - drop
  - kanban
  - slider
  - reorder
  - sortable
max_context_tokens: 1000
allowed_tools:
  - browser_snapshot
  - browser_click
  - browser_press_key
  - browser_take_screenshot
  - browser_wait_for
  - browser_drag
force_inject: false
available_only: false
slash_commands:
  - drag-and-drop

---

# Drag and Drop

## Common Drag-and-Drop Scenarios

### Kanban Boards (Trello, Jira, Notion, Linear)
- Moving cards between columns (e.g., "To Do" → "In Progress")
- Reordering cards within a column
- Elements are typically `[listitem]` or `[article]` roles inside column containers

### Sortable Lists
- Reordering items in a list (priority lists, playlist order, menu items)
- Drag handles are often indicated by a grip icon (⠿ or ⋮⋮)

### File Drop Zones
- Dragging files from the OS file manager onto a drop zone in the browser
- Drop zones often show "Drag files here" or have a dashed border
- Browser automation typically can't drag from the OS — use the file input approach instead (see file-upload-download skill)

### Range Sliders
- Dragging a slider thumb to set a value (price range, volume, timeline scrubber)
- Slider elements have role `slider` with min, max, and current value attributes

### Canvas/Diagram Editors
- Moving nodes in a visual editor (Figma, draw.io, Miro)
- These often render on `<canvas>` — not accessible via the accessibility tree
- May require coordinate-based interaction

## Performing a Drag

### If `browser_drag` is Available
The dedicated drag tool takes a source element and a target element (or coordinates):
1. Identify the source element ref (what to drag)
2. Identify the target element ref or drop zone (where to drop)
3. Execute the drag from source to target
4. Verify the element moved to the expected position

### Keyboard Alternative (More Reliable)
Many drag-and-drop implementations also support keyboard interaction:
1. Focus the draggable element (Tab to it or click it)
2. Press Space or Enter to "pick up" the item
3. Use Arrow keys to move it (Up/Down for lists, Left/Right for columns)
4. Press Space or Enter to "drop" the item
5. Verify the new position

**Prefer keyboard-based reordering when available** — it's more reliable than simulated mouse drag operations.

### Slider Interaction
For range sliders:
1. Click the slider track to roughly set the value, or
2. Focus the slider element and use Arrow keys (Left/Right or Up/Down) to adjust
3. Each arrow press typically changes the value by one step
4. Hold Shift + Arrow for larger steps on some implementations
5. Verify the value changed to the expected amount

## Verification After Drag

Drag-and-drop is one of the most failure-prone browser interactions. Always verify:
1. Take a snapshot after the drag operation
2. Check that the item appears in its new location
3. Check that it's no longer in its original location
4. For kanban boards: verify the card is in the target column
5. For lists: verify the item order changed
6. For sliders: verify the displayed value matches the expected value

## Gotchas

- **Drag-and-drop is unreliable**: Of all browser automation actions, drag-and-drop has the highest failure rate. JavaScript drag implementations vary wildly, and simulated mouse events may not trigger the same listeners as real mouse movement.
- **Framework-specific implementations**: React-DnD, react-beautiful-dnd, SortableJS, and native HTML5 drag-and-drop all handle events differently. What works for one may fail for another.
- **Canvas-based dragging**: If the drag target is rendered on a `<canvas>` element, accessibility tree refs won't work — coordinate-based interaction is required.
- **Scroll during drag**: If the target drop zone is off-screen, you may need to scroll while dragging — this is very difficult to automate reliably.
- **Drop zone highlighting**: Drop zones often highlight when a dragged item hovers over them — this visual feedback helps confirm correct targeting but may not be visible in snapshots.
- **Undo support**: If a drag operation puts an item in the wrong place, check for Ctrl+Z undo support before attempting to re-drag.

## When Drag Fails — Alternatives

If direct drag-and-drop doesn't work:

1. **Keyboard method**: Try Space to grab, Arrow keys to move, Space to drop
2. **Context menu / dropdown**: Some kanban boards offer "Move to..." options via right-click or a card menu
3. **Edit dialog**: Open the item's edit view and change its status/position through a form field (e.g., change the "Status" dropdown from "To Do" to "In Progress")
4. **API shortcut**: If the app has keyboard shortcuts for moving items, use those instead
5. **Report to user**: If all methods fail, explain the limitation and ask the user to perform the drag manually

## Tips

- Always try the keyboard approach first for kanban boards and sortable lists — it's significantly more reliable than mouse-based dragging
- For sliders, direct clicking on the track at the approximate position is often easier than dragging the thumb
- After a failed drag attempt, take a screenshot to see if the drag was partially completed (item floating, drop zone highlighted)
- When reordering lists, if you need to move an item more than a few positions, look for a "position" or "order" field in the item's settings instead of dragging
