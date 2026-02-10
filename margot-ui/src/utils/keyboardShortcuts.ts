export interface KeyboardShortcutHandlers {
  onSend?: () => void;
  onClear?: () => void;
  onNewChat?: () => void;
  onFocusInput?: () => void;
  onToggleSidebar?: () => void;
  onFocusSearch?: () => void;
  onClearSearch?: () => void;
}

export const setupKeyboardShortcuts = (handlers: KeyboardShortcutHandlers) => {
  const isTypingTarget = (target: EventTarget | null): boolean => {
    if (!(target instanceof HTMLElement)) {
      return false;
    }

    const tagName = target.tagName.toLowerCase();
    if (tagName === 'input' || tagName === 'textarea' || tagName === 'select') {
      return true;
    }

    return target.isContentEditable;
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    const isMac = navigator.platform.toUpperCase().indexOf('MAC') >= 0;
    const modKey = isMac ? e.metaKey : e.ctrlKey;

    // Cmd+K or Ctrl+K: Focus search
    if (modKey && e.key === 'k') {
      e.preventDefault();
      handlers.onFocusSearch?.();
      return;
    }

    // Cmd+N or Ctrl+N: New chat
    if (modKey && e.key === 'n') {
      e.preventDefault();
      handlers.onNewChat?.();
      return;
    }

    // Cmd+L or Ctrl+L: Focus input
    if (modKey && e.key === 'l') {
      e.preventDefault();
      handlers.onFocusInput?.();
      return;
    }

    // Cmd+B or Ctrl+B: Toggle sidebar
    if (modKey && e.key === 'b') {
      e.preventDefault();
      handlers.onToggleSidebar?.();
      return;
    }

    // Cmd+F or Ctrl+F: Focus search
    if (modKey && e.key === 'f') {
      e.preventDefault();
      handlers.onFocusSearch?.();
      return;
    }

    // Esc: Clear search (if active)
    if (e.key === 'Escape') {
      handlers.onClearSearch?.();
      return;
    }

    // /: Focus search (unless currently typing)
    if (
      e.key === '/' &&
      !modKey &&
      !e.altKey &&
      !e.shiftKey &&
      !isTypingTarget(e.target)
    ) {
      e.preventDefault();
      handlers.onFocusSearch?.();
    }
  };

  window.addEventListener('keydown', handleKeyDown);

  return () => {
    window.removeEventListener('keydown', handleKeyDown);
  };
};
