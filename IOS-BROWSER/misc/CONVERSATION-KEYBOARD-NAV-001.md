# Ticket: Keyboard Navigation for Conversation Sidebar

**Status**: Implemented (Quick QA pass complete)  
**Priority**: Medium  
**Estimated Time**: 2-3 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-ACCORDION-001 (accordion headers need keyboard support), CONVERSATION-VIRTUAL-SCROLL-001

---

## Problem

The conversation sidebar is entirely mouse-driven. Power users and accessibility-conscious users expect keyboard navigation for efficient sidebar traversal. Once the accordion is in place with collapsible sections, keyboard navigation becomes even more important — users need a fast way to navigate without clicking through sections.

## Solution

Implement keyboard shortcuts for sidebar navigation:

| Key | Action |
|-----|--------|
| `↓` / `↑` | Move focus between conversation items |
| `Enter` | Select focused conversation |
| `←` / `→` | Collapse / Expand focused accordion section |
| `Cmd+K` or `/` | Focus search input |
| `Escape` | Clear search / return focus to list |
| `Home` / `End` | Jump to first / last item |

---

## Implementation

### Approach: Roving TabIndex

Use the roving tabindex pattern — only the currently focused item has `tabIndex={0}`, all others have `tabIndex={-1}`. This keeps the sidebar as a single tab stop in the page's tab order while allowing arrow key navigation within.

**File**: `margot-ui/src/hooks/useRovingFocus.ts`

```typescript
import { useCallback, useRef, useState } from 'react';

export function useRovingFocus(itemCount: number) {
  const [focusIndex, setFocusIndex] = useState(-1);
  const containerRef = useRef<HTMLDivElement>(null);

  const handleKeyDown = useCallback((e: React.KeyboardEvent) => {
    switch (e.key) {
      case 'ArrowDown':
        e.preventDefault();
        setFocusIndex(prev => Math.min(prev + 1, itemCount - 1));
        break;
      case 'ArrowUp':
        e.preventDefault();
        setFocusIndex(prev => Math.max(prev - 1, 0));
        break;
      case 'Home':
        e.preventDefault();
        setFocusIndex(0);
        break;
      case 'End':
        e.preventDefault();
        setFocusIndex(itemCount - 1);
        break;
    }
  }, [itemCount]);

  return { focusIndex, setFocusIndex, handleKeyDown, containerRef };
}
```

### Global Shortcut: Cmd+K / Slash

**File**: `margot-ui/src/App.tsx` (or a global keyboard handler)

```typescript
useEffect(() => {
  const handler = (e: KeyboardEvent) => {
    if ((e.metaKey && e.key === 'k') || (e.key === '/' && !isInputFocused())) {
      e.preventDefault();
      searchInputRef.current?.focus();
    }
  };
  window.addEventListener('keydown', handler);
  return () => window.removeEventListener('keydown', handler);
}, []);
```

### Accordion Navigation

When focused on an accordion header:
- `→` or `Enter`: Expand section
- `←`: Collapse section
- `↓`: Move into first item of expanded section (or skip to next header if collapsed)
- `↑`: Move to previous item or previous header

### Visual Focus Indicator

Focused conversation item gets a visible outline:
```css
.conversation-item:focus-visible {
  outline: 2px solid rgba(59, 130, 246, 0.6);
  outline-offset: -2px;
  border-radius: 6px;
}
```

### Cross-Cutting Guardrails

- Keyboard behavior must remain correct under virtualization and accordion collapse/expand states
- Validate full keyboard flows in the shared integration matrix before release

---

## iOS Considerations

Not applicable — iOS uses native touch navigation. SwiftUI `List` already supports VoiceOver accessibility.

---

## Testing Checklist

- [x] Arrow keys move focus between items
- [x] Enter selects the focused conversation
- [x] Cmd+K focuses search input from anywhere
- [x] `/` focuses search input (when not in a text field)
- [x] Escape clears search and returns focus to list
- [x] Home/End jump to first/last item
- [x] Accordion headers respond to ←/→ for collapse/expand
- [x] Focus indicator visible on keyboard navigation
- [x] Focus indicator hidden on mouse click (`:focus-visible` only)
- [x] Tab key moves past sidebar as single tab stop (roving tabindex)
- [x] Works with virtual scrolling

## Success Criteria

- [x] Full keyboard navigation through sidebar without mouse
- [x] Cmd+K search shortcut works globally
- [x] Accordion sections navigable by keyboard
- [ ] Meets WCAG 2.1 keyboard accessibility requirements (final accessibility audit pending)

### Quick QA Pass (2026-02-10)

- Verified keyboard bindings and focus movement paths are wired in list/header/item code paths.
- Confirmed `Cmd+K` search focus behavior and preserved `Cmd+B` sidebar toggle behavior.
- Added explicit escape handling path that closes search and restores roving focus back to the list.
- Kept explicit WCAG audit item open pending dedicated accessibility sweep.

---

## Related Tickets

- `CONVERSATION-ACCORDION-001.md` — Accordion headers need keyboard support
- `CONVERSATION-VIRTUAL-SCROLL-001.md` — Virtual scrolling must maintain focus state
- `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
