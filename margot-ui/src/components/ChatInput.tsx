import { useState, useRef, useEffect, KeyboardEvent, ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { FileAttachment } from '../types';
import { formatFileSize } from '../services/fileUploadApi';

export type ChatMode = 'main' | 'coding';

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
  nanoBananaEnabled?: boolean;
  onNanoBananaToggle?: () => void;
  deepResearchEnabled?: boolean;
  onDeepResearchToggle?: () => void;
  onFilesSelected?: (files: FileList) => void;
  attachments?: FileAttachment[];
  onRemoveAttachment?: (id: string) => void;
  chatMode?: ChatMode;
  onChatModeChange?: (mode: ChatMode) => void;
}

// Truncate filename to max length
const truncateFilename = (filename: string, maxLength: number = 16): string => {
  if (filename.length <= maxLength) return filename;
  const ext = filename.lastIndexOf('.') > 0 ? filename.slice(filename.lastIndexOf('.')) : '';
  const nameWithoutExt = filename.slice(0, filename.length - ext.length);
  const truncatedName = nameWithoutExt.slice(0, maxLength - ext.length - 3) + '...';
  return truncatedName + ext;
};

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
  nanoBananaEnabled = false,
  onNanoBananaToggle,
  deepResearchEnabled = false,
  onDeepResearchToggle,
  onFilesSelected,
  attachments = [],
  onRemoveAttachment,
  chatMode = 'main',
  onChatModeChange
}: ChatInputProps) => {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const actualRef = inputRef || textareaRef;
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [isFocused, setIsFocused] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [filesMenuOpen, setFilesMenuOpen] = useState(false);
  const [menuPosition, setMenuPosition] = useState<{ left: number; bottom: number } | null>(null);
  const [filesMenuPosition, setFilesMenuPosition] = useState<{ left: number; bottom: number } | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const filesMenuRef = useRef<HTMLDivElement>(null);
  const filesButtonRef = useRef<HTMLButtonElement>(null);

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

  // Close files menu when clicking outside
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      const clickedMenu = filesMenuRef.current?.contains(target);
      const clickedButton = filesButtonRef.current?.contains(target);
      if (!clickedMenu && !clickedButton) {
        setFilesMenuOpen(false);
      }
    };
    if (filesMenuOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [filesMenuOpen]);

  // Calculate menu position when it opens
  useEffect(() => {
    if (menuOpen && buttonRef.current) {
      const rect = buttonRef.current.getBoundingClientRect();
      setMenuPosition({
        left: rect.left,
        bottom: window.innerHeight - rect.top + 8
      });
    }
  }, [menuOpen]);

  // Calculate files menu position when it opens
  useEffect(() => {
    if (filesMenuOpen && filesButtonRef.current) {
      const rect = filesButtonRef.current.getBoundingClientRect();
      setFilesMenuPosition({
        left: rect.left,
        bottom: window.innerHeight - rect.top + 8
      });
    }
  }, [filesMenuOpen]);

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
      {/* Files menu rendered via portal so backdrop-filter works */}
      {filesMenuOpen && attachments.length > 1 && filesMenuPosition && createPortal(
        <div
          className="chat-input-files-menu"
          ref={filesMenuRef}
          style={{
            position: 'fixed',
            left: filesMenuPosition.left,
            bottom: filesMenuPosition.bottom
          }}
        >
          {attachments.map((file) => (
            <div
              key={file.id}
              className={`chat-input-files-menu-item ${file.status === 'uploading' ? 'uploading' : ''}`}
            >
              <span className="chat-input-files-menu-name" title={file.filename}>
                {truncateFilename(file.filename, 24)} ({formatFileSize(file.fileSizeBytes)})
                {file.status === 'uploading' && '...'}
                {file.status === 'error' && ' !'}
              </span>
              {onRemoveAttachment && file.status !== 'uploading' && (
                <button
                  type="button"
                  className="chat-input-files-menu-remove"
                  onClick={() => onRemoveAttachment(file.id)}
                  aria-label="Remove file"
                >
                  x
                </button>
              )}
            </div>
          ))}
        </div>,
        document.body
      )}
      {menuOpen && menuPosition && createPortal(
        <div
          className="chat-input-menu"
          ref={menuRef}
          style={{
            position: 'fixed',
            left: menuPosition.left,
            bottom: menuPosition.bottom
          }}
        >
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
              <span style={{ fontSize: '14px', filter: 'grayscale(1) brightness(10)' }}>🔗</span>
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
          {onNanoBananaToggle && (
            <button
              type="button"
              onClick={() => {
                onNanoBananaToggle();
                setMenuOpen(false);
              }}
              className={`chat-input-menu-item ${nanoBananaEnabled ? 'active' : ''}`}
            >
              <span style={{ fontSize: '14px', filter: 'grayscale(1) brightness(10)' }}>🍌</span>
              <span>Nano Banana</span>
              {nanoBananaEnabled && (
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
          {onDeepResearchToggle && (
            <button
              type="button"
              onClick={() => {
                onDeepResearchToggle();
                setMenuOpen(false);
              }}
              className={`chat-input-menu-item ${deepResearchEnabled ? 'active' : ''}`}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="11" cy="11" r="8"/>
                <path d="M21 21l-4.35-4.35"/>
                <path d="M11 8v6"/>
                <path d="M8 11h6"/>
              </svg>
              <span>Deep Research</span>
              {deepResearchEnabled && (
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
          {onChatModeChange && (
            <button
              type="button"
              onClick={() => {
                onChatModeChange(chatMode === 'main' ? 'coding' : 'main');
                setMenuOpen(false);
              }}
              className={`chat-input-menu-item ${chatMode === 'coding' ? 'active' : ''}`}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="white" xmlns="http://www.w3.org/2000/svg">
                <path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/>
              </svg>
              <span>Coding Agent</span>
              {chatMode === 'coding' && (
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
        </div>,
        document.body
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
              className={`chat-input-plus-button ${reasoningEnabled || nanoBananaEnabled || attachments.length > 0 ? 'has-active' : ''}`}
              title="Options"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <line x1="12" y1="5" x2="12" y2="19"/>
                <line x1="5" y1="12" x2="19" y2="12"/>
              </svg>
            </button>
            {chatMode === 'coding' && (
              <span className="chat-input-active-indicator chat-input-coding-indicator">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor" style={{ marginRight: '4px' }}>
                  <path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/>
                </svg>
                Coding Agent
              </span>
            )}
            {nanoBananaEnabled && (
              <span className="chat-input-active-indicator chat-input-nano-banana-indicator">🍌 Nano Banana</span>
            )}
            {deepResearchEnabled && (
              <span className="chat-input-active-indicator chat-input-deep-research-indicator">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ marginRight: '4px' }}>
                  <circle cx="11" cy="11" r="8"/>
                  <path d="M21 21l-4.35-4.35"/>
                </svg>
                Deep Research
              </span>
            )}
            {reasoningEnabled && (
              <span className="chat-input-active-indicator">Reasoning</span>
            )}
            {attachments.length === 1 && (
              <span
                className={`chat-input-active-indicator chat-input-file-indicator ${attachments[0].status === 'uploading' ? 'uploading' : ''}`}
                title={attachments[0].filename}
              >
                {truncateFilename(attachments[0].filename)} ({formatFileSize(attachments[0].fileSizeBytes)})
                {attachments[0].status === 'uploading' && '...'}
                {attachments[0].status === 'error' && ' !'}
                {onRemoveAttachment && attachments[0].status !== 'uploading' && (
                  <button
                    type="button"
                    className="chat-input-file-remove"
                    onClick={() => onRemoveAttachment(attachments[0].id)}
                    aria-label="Remove file"
                  >
                    x
                  </button>
                )}
              </span>
            )}
            {attachments.length > 1 && (
              <button
                ref={filesButtonRef}
                type="button"
                className="chat-input-active-indicator chat-input-files-button"
                onClick={() => setFilesMenuOpen(!filesMenuOpen)}
              >
                {attachments.length} Files Added
              </button>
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

