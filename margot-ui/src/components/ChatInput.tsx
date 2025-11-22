import { useState, useRef, useEffect, KeyboardEvent, ReactNode } from 'react';

interface ChatInputProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  disabled?: boolean;
  placeholder?: string;
  inputRef?: React.RefObject<HTMLTextAreaElement>;
  voiceButton?: ReactNode;
  reasoningEnabled?: boolean;
  onReasoningToggle?: () => void;
}

export const ChatInput = ({
  value,
  onChange,
  onSubmit,
  disabled = false,
  placeholder = 'Ask Margot anything...',
  inputRef,
  voiceButton,
  reasoningEnabled = false,
  onReasoningToggle
}: ChatInputProps) => {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const actualRef = inputRef || textareaRef;
  const [isFocused, setIsFocused] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

  // Close menu when clicking outside
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      const clickedMenu = menuRef.current?.contains(target);
      const clickedButton = buttonRef.current?.contains(target);
      if (!clickedMenu && !clickedButton) {
        setMenuOpen(false);
      }
    };
    if (menuOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [menuOpen]);

  // Auto-resize textarea
  useEffect(() => {
    const textarea = actualRef.current;
    if (textarea) {
      textarea.style.height = 'auto';
      const scrollHeight = textarea.scrollHeight;
      const maxHeight = 5 * 24; // 5 lines * line-height (24px)
      textarea.style.height = `${Math.min(scrollHeight, maxHeight)}px`;
      if (scrollHeight > maxHeight) {
        textarea.style.overflowY = 'auto';
      } else {
        textarea.style.overflowY = 'hidden';
      }
    }
  }, [value, actualRef]);

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (value.trim() && !disabled) {
        onSubmit();
      }
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (value.trim() && !disabled) {
      onSubmit();
    }
  };

  const isDisabled = disabled || !value.trim();

  return (
    <form onSubmit={handleSubmit} className="chat-input-form">
      {/* Menu rendered OUTSIDE wrapper so backdrop-filter works */}
      {menuOpen && (
        <div className="chat-input-menu" ref={menuRef}>
          {onReasoningToggle && (
            <button
              type="button"
              onClick={() => {
                onReasoningToggle();
                setMenuOpen(false);
              }}
              className={`chat-input-menu-item ${reasoningEnabled ? 'active' : ''}`}
            >
              Enable Reasoning
            </button>
          )}
        </div>
      )}
      <div className={`chat-input-wrapper ${isFocused ? 'focused' : ''}`}>
        <textarea
          ref={actualRef}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          onFocus={() => setIsFocused(true)}
          onBlur={() => setIsFocused(false)}
          disabled={disabled}
          placeholder={placeholder}
          className="chat-input-textarea"
          rows={1}
        />
        <div className="chat-input-bottom-row">
          <div className="chat-input-options-inner">
            <button
              ref={buttonRef}
              type="button"
              onClick={() => setMenuOpen(!menuOpen)}
              className={`chat-input-plus-button ${reasoningEnabled ? 'has-active' : ''}`}
              title="Options"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <line x1="12" y1="5" x2="12" y2="19"/>
                <line x1="5" y1="12" x2="19" y2="12"/>
              </svg>
            </button>
            {reasoningEnabled && (
              <span className="chat-input-active-indicator">Reasoning</span>
            )}
          </div>
          <div className="chat-input-actions">
            <button
              type="submit"
              disabled={isDisabled}
              className="chat-input-send-button"
              title="Send (Enter)"
            >
              Send
            </button>
            {voiceButton}
          </div>
        </div>
      </div>
      <div className="chat-input-hint-outer">
        <span className="chat-input-hint">Shift+Enter for new line</span>
      </div>
    </form>
  );
};

