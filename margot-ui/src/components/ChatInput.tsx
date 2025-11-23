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
  onFilesSelected?: (files: FileList) => void;
}

export const ChatInput = ({
  value,
  onChange,
  onSubmit,
  disabled = false,
  placeholder = 'The work is mysterious and important...',
  inputRef,
  voiceButton,
  reasoningEnabled = false,
  onReasoningToggle,
  onFilesSelected
}: ChatInputProps) => {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const actualRef = inputRef || textareaRef;
  const fileInputRef = useRef<HTMLInputElement>(null);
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

  const handleFileSelect = () => {
    fileInputRef.current?.click();
    setMenuOpen(false);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (files && files.length > 0 && onFilesSelected) {
      onFilesSelected(files);
    }
    // Reset input so same file can be selected again
    e.target.value = '';
  };

  return (
    <form onSubmit={handleSubmit} className="chat-input-form">
      {/* Hidden file input */}
      <input
        type="file"
        ref={fileInputRef}
        onChange={handleFileChange}
        style={{ display: 'none' }}
        multiple
      />
      {/* Menu rendered OUTSIDE wrapper so backdrop-filter works */}
      {menuOpen && (
        <div className="chat-input-menu" ref={menuRef}>
          <button
            type="button"
            onClick={handleFileSelect}
            className="chat-input-menu-item"
          >
            <svg
              width="14"
              height="14"
              viewBox="0 0 16 16"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
            >
              <path
                d="M14 10V12.6667C14 13.0203 13.8595 13.3594 13.6095 13.6095C13.3594 13.8595 13.0203 14 12.6667 14H3.33333C2.97971 14 2.64057 13.8595 2.39052 13.6095C2.14048 13.3594 2 13.0203 2 12.6667V10"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <path
                d="M11.3333 5.33333L8 2L4.66667 5.33333"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <path
                d="M8 2V10"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span>Add Files</span>
          </button>
          {onReasoningToggle && (
            <button
              type="button"
              onClick={() => {
                onReasoningToggle();
                setMenuOpen(false);
              }}
              className={`chat-input-menu-item ${reasoningEnabled ? 'active' : ''}`}
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <path
                  d="M8 2V14M8 2C6.89543 2 6 2.89543 6 4M8 2C9.10457 2 10 2.89543 10 4M8 14C6.89543 14 6 13.1046 6 12M8 14C9.10457 14 10 13.1046 10 12"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
                <circle cx="8" cy="8" r="2" stroke="currentColor" strokeWidth="1.5" />
              </svg>
              <span>Enable Reasoning</span>
              {reasoningEnabled && (
                <svg
                  className="chat-input-menu-check"
                  width="14"
                  height="14"
                  viewBox="0 0 16 16"
                  fill="none"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <path
                    d="M13 4L6 11L3 8"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              )}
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

