import { useState, useRef, useEffect, KeyboardEvent, ReactNode } from 'react';

interface ChatInputProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  disabled?: boolean;
  placeholder?: string;
  inputRef?: React.RefObject<HTMLTextAreaElement>;
  voiceButton?: ReactNode;
}

export const ChatInput = ({
  value,
  onChange,
  onSubmit,
  disabled = false,
  placeholder = 'Ask Margot anything...',
  inputRef,
  voiceButton
}: ChatInputProps) => {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const actualRef = inputRef || textareaRef;
  const [isFocused, setIsFocused] = useState(false);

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
      <div className="chat-input-hint">
        Press Enter to send, Shift+Enter for new line
      </div>
    </form>
  );
};

