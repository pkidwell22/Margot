import { useState, useRef, useEffect, KeyboardEvent, ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { FileAttachment } from '../types';
import { formatFileSize } from '../services/fileUploadApi';
import { Brain, Play, Plus, Paperclip, Zap, Link, Search, Microscope, Video, Monitor, Globe } from 'lucide-react';
import { Contact } from '../hooks/useContacts';
import { CorporateAdBanner } from './CorporateAdBanner';

export type ChatMode = 'main' | 'coding';

// Control mode type for computer/browser control
export type ControlMode = 'none' | 'mac' | 'browser';

interface ChatInputProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  disabled?: boolean;
  placeholder?: string;
  inputRef?: React.RefObject<HTMLTextAreaElement | null>;
  voiceButton?: ReactNode;
  reasoningEnabled?: boolean;
  onReasoningToggle?: () => void;
  nanoBananaEnabled?: boolean;
  onNanoBananaToggle?: () => void;
  veoEnabled?: boolean;
  onVeoToggle?: () => void;
  sora2Enabled?: boolean;
  onSora2Toggle?: () => void;
  deepResearchEnabled?: boolean;
  onDeepResearchToggle?: () => void;
  deepResearchV2Active?: boolean;
  onDeepResearchV2Toggle?: () => void;
  onFilesSelected?: (files: FileList) => void;
  attachments?: FileAttachment[];
  onRemoveAttachment?: (id: string) => void;
  chatMode?: ChatMode;
  onChatModeChange?: (mode: ChatMode) => void;
  contacts?: Contact[];
  adsEnabled?: boolean;
  // Control modes for computer/browser automation
  controlMode?: ControlMode;
  onControlModeChange?: (mode: ControlMode) => void;
  browserConnected?: boolean;
}

// Truncate filename to max length
const truncateFilename = (filename: string, maxLength: number = 16): string => {
  if (filename.length <= maxLength) return filename;
  const ext = filename.lastIndexOf('.') > 0 ? filename.slice(filename.lastIndexOf('.')) : '';
  const nameWithoutExt = filename.slice(0, filename.length - ext.length);
  const truncatedName = nameWithoutExt.slice(0, maxLength - ext.length - 3) + '...';
  return truncatedName + ext;
};

// Slash command menu options
interface SlashCommand {
  id: string;
  label: string;
  action: () => void;
  isActive?: boolean;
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
  nanoBananaEnabled = false,
  onNanoBananaToggle,
  veoEnabled = false,
  onVeoToggle,
  sora2Enabled = false,
  onSora2Toggle,
  deepResearchEnabled = false,
  onDeepResearchToggle,
  deepResearchV2Active = false,
  onDeepResearchV2Toggle,
  onFilesSelected,
  attachments = [],
  onRemoveAttachment,
  chatMode = 'main',
  onChatModeChange,
  contacts = [],
  adsEnabled = true,
  controlMode = 'none',
  onControlModeChange,
  browserConnected = false,
}: ChatInputProps) => {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const actualRef = inputRef || textareaRef;
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [isFocused, setIsFocused] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [brainMenuOpen, setBrainMenuOpen] = useState(false);
  const [filesMenuOpen, setFilesMenuOpen] = useState(false);
  const [menuPosition, setMenuPosition] = useState<{ left: number; bottom: number } | null>(null);
  const [brainMenuPosition, setBrainMenuPosition] = useState<{ left: number; bottom: number } | null>(null);
  const [filesMenuPosition, setFilesMenuPosition] = useState<{ left: number; bottom: number } | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const brainMenuRef = useRef<HTMLDivElement>(null);
  const brainButtonRef = useRef<HTMLButtonElement>(null);
  const filesMenuRef = useRef<HTMLDivElement>(null);
  const filesButtonRef = useRef<HTMLButtonElement>(null);

  // Slash command menu state
  const [slashMenuOpen, setSlashMenuOpen] = useState(false);
  const [slashMenuIndex, setSlashMenuIndex] = useState(0);
  const [slashFilter, setSlashFilter] = useState('');
  const [slashStartIndex, setSlashStartIndex] = useState(-1);
  const slashMenuRef = useRef<HTMLDivElement>(null);

  // @ Mention menu state
  const [mentionMenuOpen, setMentionMenuOpen] = useState(false);
  const [mentionMenuIndex, setMentionMenuIndex] = useState(0);
  const [mentionFilter, setMentionFilter] = useState('');
  const [mentionStartIndex, setMentionStartIndex] = useState(-1);
  const mentionMenuRef = useRef<HTMLDivElement>(null);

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

  // Close brain menu when clicking outside
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      const clickedMenu = brainMenuRef.current?.contains(target);
      const clickedButton = brainButtonRef.current?.contains(target);
      if (!clickedMenu && !clickedButton) {
        setBrainMenuOpen(false);
      }
    };
    if (brainMenuOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [brainMenuOpen]);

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

  // Calculate brain menu position when it opens
  useEffect(() => {
    if (brainMenuOpen && brainButtonRef.current) {
      const rect = brainButtonRef.current.getBoundingClientRect();
      setBrainMenuPosition({
        left: rect.left,
        bottom: window.innerHeight - rect.top + 8
      });
    }
  }, [brainMenuOpen]);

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

  // Build slash commands array
  const slashCommands: SlashCommand[] = [
    ...(onDeepResearchToggle ? [{
      id: 'light-research',
      label: 'Light Research',
      action: () => { onDeepResearchToggle(); },
      isActive: deepResearchEnabled,
    }] : []),
    ...(onDeepResearchV2Toggle ? [{
      id: 'deep-research',
      label: 'Deep Research',
      action: () => { onDeepResearchV2Toggle(); },
      isActive: deepResearchV2Active,
    }] : []),
    ...(onReasoningToggle ? [{
      id: 'reasoning',
      label: 'Enable Reasoning',
      action: () => { onReasoningToggle(); },
      isActive: reasoningEnabled,
    }] : []),
    ...(onChatModeChange ? [{
      id: 'coding',
      label: 'Coding Agent',
      action: () => { onChatModeChange(chatMode === 'main' ? 'coding' : 'main'); },
      isActive: chatMode === 'coding',
    }] : []),
    ...(onNanoBananaToggle ? [{
      id: 'nano-banana',
      label: 'Nano Banana',
      action: () => { onNanoBananaToggle(); },
      isActive: nanoBananaEnabled,
    }] : []),
    ...(onVeoToggle ? [{
      id: 'veo',
      label: 'Veo 3.1',
      action: () => { onVeoToggle(); },
      isActive: veoEnabled,
    }] : []),
    ...(onSora2Toggle ? [{
      id: 'sora2',
      label: 'Sora 2',
      action: () => { onSora2Toggle(); },
      isActive: sora2Enabled,
    }] : []),
    // Control mode commands
    ...(onControlModeChange ? [{
      id: 'computer',
      label: 'Computer Control',
      action: () => { onControlModeChange(controlMode === 'mac' ? 'none' : 'mac'); },
      isActive: controlMode === 'mac',
    }] : []),
    ...(onControlModeChange ? [{
      id: 'browser',
      label: 'Browser Control',
      action: () => { onControlModeChange(controlMode === 'browser' ? 'none' : 'browser'); },
      isActive: controlMode === 'browser',
    }] : []),
    {
      id: 'files',
      label: 'Add Files',
      action: () => { fileInputRef.current?.click(); },
      isActive: attachments.length > 0,
    },
  ];

  // Filter commands based on slash input
  const filteredCommands = slashCommands.filter(cmd =>
    cmd.label.toLowerCase().includes(slashFilter.toLowerCase())
  );

  // Filter contacts based on @ mention
  const filteredContacts = contacts.filter(contact =>
    contact.name.toLowerCase().includes(mentionFilter.toLowerCase()) ||
    contact.email.toLowerCase().includes(mentionFilter.toLowerCase())
  );

  // Detect @ mention input
  useEffect(() => {
    // Find the last @ symbol that's not part of an email
    const lastAtIndex = value.lastIndexOf('@');
    if (lastAtIndex >= 0) {
      // Check if this @ is at the start or preceded by whitespace (not part of email)
      const charBefore = lastAtIndex > 0 ? value[lastAtIndex - 1] : ' ';
      if (charBefore === ' ' || charBefore === '\n' || lastAtIndex === 0) {
        const textAfterAt = value.slice(lastAtIndex + 1);
        // Only show menu if there's no space after @ (still typing the mention)
        if (!textAfterAt.includes(' ')) {
          setMentionFilter(textAfterAt);
          setMentionStartIndex(lastAtIndex);
          setMentionMenuOpen(true);
          setMentionMenuIndex(0);
          return;
        }
      }
    }
    setMentionMenuOpen(false);
    setMentionFilter('');
    setMentionStartIndex(-1);
  }, [value]);

  // Close mention menu when clicking outside
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (!mentionMenuRef.current?.contains(target) && !actualRef.current?.contains(target)) {
        setMentionMenuOpen(false);
      }
    };
    if (mentionMenuOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [mentionMenuOpen, actualRef]);

  // Detect slash command input at word boundaries
  useEffect(() => {
    const textarea = actualRef.current;
    if (!textarea) return;

    const cursorPos = textarea.selectionStart;

    // Find the last "/" before or at cursor that's at a word boundary
    // (preceded by space or at start of input)
    let slashPos = -1;
    for (let i = cursorPos - 1; i >= 0; i--) {
      const char = value[i];
      if (char === '/') {
        // Check if this "/" is at a word boundary
        const prevChar = i > 0 ? value[i - 1] : ' ';
        if (prevChar === ' ' || prevChar === '\n' || i === 0) {
          slashPos = i;
          break;
        }
      }
      // Stop searching if we hit a space (no slash command in progress)
      if (char === ' ' || char === '\n') {
        break;
      }
    }

    if (slashPos !== -1) {
      // Extract filter text from after "/" to cursor position
      const filter = value.slice(slashPos + 1, cursorPos);
      // Only show menu if filter doesn't contain spaces (still typing the command)
      if (!filter.includes(' ')) {
        setSlashFilter(filter);
        setSlashStartIndex(slashPos);
        setSlashMenuOpen(true);
        setSlashMenuIndex(0);
        return;
      }
    }

    setSlashMenuOpen(false);
    setSlashFilter('');
    setSlashStartIndex(-1);
  }, [value, actualRef]);

  // Close slash menu when clicking outside
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (!slashMenuRef.current?.contains(target) && !actualRef.current?.contains(target)) {
        setSlashMenuOpen(false);
      }
    };
    if (slashMenuOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [slashMenuOpen, actualRef]);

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

  // Select a slash command
  const selectSlashCommand = (command: SlashCommand) => {
    command.action();
    // Remove the /command from the input, keeping surrounding text
    if (slashStartIndex !== -1) {
      const beforeSlash = value.slice(0, slashStartIndex);
      const afterCommand = value.slice(slashStartIndex + 1 + slashFilter.length);
      // Trim leading space if the slash was at position 0 and there's trailing content
      const newValue = (beforeSlash + afterCommand).trim();
      onChange(newValue);
    } else {
      onChange(''); // Fallback: clear the input
    }
    setSlashMenuOpen(false);
    setSlashFilter('');
    setSlashStartIndex(-1);
  };

  // Select a contact mention
  const selectMention = (contact: Contact) => {
    // Replace @filter with just the email address
    const beforeMention = value.slice(0, mentionStartIndex);
    const afterMention = value.slice(mentionStartIndex + 1 + mentionFilter.length);
    const newValue = `${beforeMention}${contact.email}${afterMention ? afterMention : ' '}`;
    onChange(newValue);
    setMentionMenuOpen(false);
    setMentionFilter('');
    setMentionStartIndex(-1);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    // Handle mention menu navigation
    if (mentionMenuOpen && filteredContacts.length > 0) {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        setMentionMenuIndex(prev => (prev + 1) % filteredContacts.length);
        return;
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault();
        setMentionMenuIndex(prev => (prev - 1 + filteredContacts.length) % filteredContacts.length);
        return;
      }
      if (e.key === 'Enter' || e.key === 'Tab') {
        e.preventDefault();
        selectMention(filteredContacts[mentionMenuIndex]);
        return;
      }
      if (e.key === 'Escape') {
        e.preventDefault();
        setMentionMenuOpen(false);
        return;
      }
    }

    // Handle slash menu navigation
    if (slashMenuOpen && filteredCommands.length > 0) {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        setSlashMenuIndex(prev => (prev + 1) % filteredCommands.length);
        return;
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault();
        setSlashMenuIndex(prev => (prev - 1 + filteredCommands.length) % filteredCommands.length);
        return;
      }
      if (e.key === 'Enter' || e.key === 'Tab') {
        e.preventDefault();
        selectSlashCommand(filteredCommands[slashMenuIndex]);
        return;
      }
      if (e.key === 'Escape') {
        e.preventDefault();
        // Remove just the /command portion, keep surrounding text
        if (slashStartIndex !== -1) {
          const beforeSlash = value.slice(0, slashStartIndex);
          const afterCommand = value.slice(slashStartIndex + 1 + slashFilter.length);
          onChange((beforeSlash + afterCommand).trim());
        }
        setSlashMenuOpen(false);
        setSlashFilter('');
        setSlashStartIndex(-1);
        return;
      }
    }

    // Normal enter to send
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

  const hasStatusIndicators =
    chatMode === 'coding' ||
    nanoBananaEnabled ||
    veoEnabled ||
    sora2Enabled ||
    deepResearchEnabled ||
    deepResearchV2Active ||
    reasoningEnabled ||
    controlMode !== 'none' ||
    attachments.length > 0;

  const showStatusRow = adsEnabled || hasStatusIndicators;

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
            className={`chat-input-menu-item ${attachments.length > 0 ? 'active' : ''}`}
          >
            <Paperclip size={14} />
            <span>Add Files</span>
          </button>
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
          {onVeoToggle && (
            <button
              type="button"
              onClick={() => {
                onVeoToggle();
                setMenuOpen(false);
              }}
              className={`chat-input-menu-item ${veoEnabled ? 'active' : ''}`}
            >
              <Play size={14} fill="currentColor" />
              <span>Veo 3.1</span>
              {veoEnabled && (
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
          {onSora2Toggle && (
            <button
              type="button"
              onClick={() => {
                onSora2Toggle();
                setMenuOpen(false);
              }}
              className={`chat-input-menu-item ${sora2Enabled ? 'active' : ''}`}
            >
              <Video size={14} />
              <span>Sora 2</span>
              {sora2Enabled && (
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
              <Zap size={14} fill="currentColor" />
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
          {/* Control Mode Buttons */}
          {onControlModeChange && (
            <button
              type="button"
              onClick={() => {
                onControlModeChange(controlMode === 'mac' ? 'none' : 'mac');
                setMenuOpen(false);
              }}
              className={`chat-input-menu-item ${controlMode === 'mac' ? 'active' : ''}`}
            >
              <Monitor size={14} />
              <span>Computer</span>
              {controlMode === 'mac' && (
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
          {onControlModeChange && (
            <button
              type="button"
              onClick={() => {
                onControlModeChange(controlMode === 'browser' ? 'none' : 'browser');
                setMenuOpen(false);
              }}
              className={`chat-input-menu-item ${controlMode === 'browser' ? 'active' : ''}`}
              title={browserConnected ? 'Chrome connected' : 'Chrome not connected - Launch with CDP'}
            >
              <Globe size={14} />
              <span>Browser</span>
              {!browserConnected && controlMode !== 'browser' && (
                <span style={{ fontSize: '10px', opacity: 0.6, marginLeft: '4px' }}>(offline)</span>
              )}
              {controlMode === 'browser' && (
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
      {brainMenuOpen && brainMenuPosition && createPortal(
        <div
          className="chat-input-menu"
          ref={brainMenuRef}
          style={{
            position: 'fixed',
            left: brainMenuPosition.left,
            bottom: brainMenuPosition.bottom
          }}
        >
          {onReasoningToggle && (
            <button
              type="button"
              onClick={() => {
                onReasoningToggle();
                setBrainMenuOpen(false);
              }}
              className={`chat-input-menu-item ${reasoningEnabled ? 'active' : ''}`}
            >
              <Link size={14} />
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
          {onDeepResearchToggle && (
            <button
              type="button"
              onClick={() => {
                onDeepResearchToggle();
                setBrainMenuOpen(false);
              }}
              className={`chat-input-menu-item ${deepResearchEnabled ? 'active' : ''}`}
            >
              <Search size={14} />
              <span>Light Research</span>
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
          {onDeepResearchV2Toggle && (
            <button
              type="button"
              onClick={() => {
                onDeepResearchV2Toggle();
                setBrainMenuOpen(false);
              }}
              className={`chat-input-menu-item ${deepResearchV2Active ? 'active' : ''}`}
            >
              <Microscope size={14} />
              <span>Deep Research</span>
              {deepResearchV2Active && (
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
      {/* Slash Command Menu */}
      {slashMenuOpen && filteredCommands.length > 0 && actualRef.current && createPortal(
        <div
          className="slash-command-menu"
          ref={slashMenuRef}
          style={{
            position: 'fixed',
            left: actualRef.current.getBoundingClientRect().left,
            bottom: window.innerHeight - actualRef.current.getBoundingClientRect().top + 8,
            width: Math.min(400, actualRef.current.getBoundingClientRect().width),
          }}
        >
          {filteredCommands.map((cmd, index) => (
            <button
              key={cmd.id}
              type="button"
              className={`slash-command-item ${index === slashMenuIndex ? 'selected' : ''} ${cmd.isActive ? 'active' : ''}`}
              onClick={() => selectSlashCommand(cmd)}
              onMouseEnter={() => setSlashMenuIndex(index)}
            >
              <span className="slash-command-label">{cmd.label}</span>
              {cmd.isActive && (
                <svg
                  className="slash-command-check"
                  width="14"
                  height="14"
                  viewBox="0 0 16 16"
                  fill="none"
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
          ))}
        </div>,
        document.body
      )}
      {/* @ Mention Menu */}
      {mentionMenuOpen && actualRef.current && createPortal(
        <div
          className="mention-menu"
          ref={mentionMenuRef}
          style={{
            position: 'fixed',
            left: actualRef.current.getBoundingClientRect().left,
            bottom: window.innerHeight - actualRef.current.getBoundingClientRect().top + 8,
            width: Math.min(300, actualRef.current.getBoundingClientRect().width),
          }}
        >
          {filteredContacts.length === 0 ? (
            <div className="mention-empty">
              {contacts.length === 0
                ? 'No contacts yet. Add contacts from the menu.'
                : 'No matching contacts'
              }
            </div>
          ) : (
            filteredContacts.map((contact, index) => (
              <button
                key={contact.id}
                type="button"
                className={`mention-item ${index === mentionMenuIndex ? 'selected' : ''}`}
                onClick={() => selectMention(contact)}
                onMouseEnter={() => setMentionMenuIndex(index)}
              >
                <div className="mention-item-avatar">
                  {contact.name.charAt(0).toUpperCase()}
                </div>
                <div className="mention-item-details">
                  <span className="mention-item-name">{contact.name}</span>
                  <span className="mention-item-email">{contact.email}</span>
                </div>
              </button>
            ))
          )}
        </div>,
        document.body
      )}
      <div className={`chat-input-wrapper ${isFocused ? 'focused' : ''}`}>
        <div className="chat-input-main-row">
          <div className="chat-input-main-left">
            <button
              ref={buttonRef}
              type="button"
              onClick={() => setMenuOpen(!menuOpen)}
              className={`chat-input-plus-button ${nanoBananaEnabled || veoEnabled || sora2Enabled || chatMode === 'coding' || attachments.length > 0 || controlMode !== 'none' ? 'has-active' : ''}`}
              title="Options"
            >
              <Plus size={14} />
            </button>
            <button
              ref={brainButtonRef}
              type="button"
              onClick={() => setBrainMenuOpen(!brainMenuOpen)}
              className={`chat-input-brain-button ${reasoningEnabled || deepResearchEnabled || deepResearchV2Active ? 'has-active' : ''}`}
              title="Thinking Options"
            >
              <Brain size={14} />
            </button>
          </div>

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

        {showStatusRow && (
          <div className="chat-input-status-row">
            {adsEnabled && <CorporateAdBanner />}
            {chatMode === 'coding' && (
              <span className="chat-input-active-indicator chat-input-coding-indicator" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                <Zap size={12} fill="currentColor" />
                Coding Agent
              </span>
            )}
            {nanoBananaEnabled && (
              <span className="chat-input-active-indicator chat-input-nano-banana-indicator">🍌 Nano Banana</span>
            )}
            {veoEnabled && (
              <span className="chat-input-active-indicator chat-input-veo-indicator" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                <Play size={12} fill="currentColor" />
                Veo 3.1
              </span>
            )}
            {sora2Enabled && (
              <span className="chat-input-active-indicator chat-input-sora2-indicator" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                <Video size={12} />
                Sora 2
              </span>
            )}
            {deepResearchEnabled && (
              <span className="chat-input-active-indicator chat-input-light-research-indicator" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                <Search size={12} />
                Light Research
              </span>
            )}
            {deepResearchV2Active && (
              <span className="chat-input-active-indicator chat-input-deep-research-indicator" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                <Microscope size={12} />
                Deep Research
              </span>
            )}
            {reasoningEnabled && (
              <span className="chat-input-active-indicator chat-input-reasoning-indicator" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                <Link size={12} />
                Reasoning
              </span>
            )}
            {controlMode === 'mac' && (
              <span className="chat-input-active-indicator chat-input-control-indicator" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                <Monitor size={12} />
                Computer
              </span>
            )}
            {controlMode === 'browser' && (
              <span
                className="chat-input-active-indicator chat-input-control-indicator"
                style={{ display: 'flex', alignItems: 'center', gap: '4px' }}
                title={browserConnected ? 'Chrome connected' : 'Chrome not connected'}
              >
                <Globe size={12} />
                Browser
                {!browserConnected && (
                  <span style={{ fontSize: '10px', opacity: 0.7, color: '#ff9500' }}>(offline)</span>
                )}
              </span>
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
        )}
        <div className="chat-input-hint-outer">
          <span className="chat-input-hint">Shift+Enter for new line</span>
        </div>
      </div>
    </form>
  );
};
