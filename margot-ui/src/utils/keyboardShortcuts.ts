export interface KeyboardShortcutHandlers {
  onSend?: () => void;
  onClear?: () => void;
  onNewChat?: () => void;
  onFocusInput?: () => void;
}

export const setupKeyboardShortcuts = (handlers: KeyboardShortcutHandlers) => {
  const handleKeyDown = (e: KeyboardEvent) => {
    const isMac = navigator.platform.toUpperCase().indexOf('MAC') >= 0;
    const modKey = isMac ? e.metaKey : e.ctrlKey;

    // Cmd+K or Ctrl+K: Clear chat
    if (modKey && e.key === 'k') {
      e.preventDefault();
      handlers.onClear?.();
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
  };

  window.addEventListener('keydown', handleKeyDown);

  return () => {
    window.removeEventListener('keydown', handleKeyDown);
  };
};

