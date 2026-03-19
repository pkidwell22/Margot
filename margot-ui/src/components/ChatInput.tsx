import { useState, useRef, useEffect, KeyboardEvent, ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { FileAttachment } from '../types';
import { formatFileSize } from '../services/fileUploadApi';
import { Brain, Play, Plus, Paperclip, Link, Search, Microscope, Video, Monitor, Globe, CheckCircle2 } from 'lucide-react';
import { Contact } from '../hooks/useContacts';
import { SkillSummary } from '../services/skillsApi';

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
  modelPicker?: ReactNode;
  thinkingLevelPicker?: ReactNode;
  webProviderPicker?: ReactNode;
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
  contacts?: Contact[];
  // Control modes for computer/browser automation
  controlMode?: ControlMode;
  onControlModeChange?: (mode: ControlMode) => void;
  browserConnected?: boolean;
  queuedSkills?: SkillSummary[];
  onQueueSkill?: (skill: SkillSummary) => void;
  onRemoveQueuedSkill?: (skillName: string) => void;
  onClearQueuedSkills?: () => void;
  slashSkills?: SkillSummary[];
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
  description?: string;
  keywords?: string[];
  meta?: string;
  action: () => void;
  isActive?: boolean;
  skill?: SkillSummary;
}

const getSlashCommandLabel = (skill: SkillSummary): string => {
  const explicitCommand = skill.slash_commands?.[0]?.trim();
  if (explicitCommand) {
    return `/${explicitCommand.replace(/^\//, '')}`;
  }

  return `/${skill.name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')}`;
};

const inferSkillArchetype = (skill: SkillSummary): SkillSummary['archetype'] => {
  if (skill.archetype) return skill.archetype;
  if (skill.agent_types?.includes('browser')) return 'browser';
  if (
    skill.name.includes('email') ||
    skill.tags?.some((tag) => /email|gmail|inbox|labels?/i.test(tag))
  ) {
    return 'email_labels';
  }
  if (
    skill.requires?.connections?.includes('marketing') ||
    skill.tags?.some((tag) => /analytics|ga4|gsc|gmc|report|pagespeed|marketing/i.test(tag)) ||
    skill.name.includes('ga4')
  ) {
    return 'marketing';
  }
  return 'regular';
};

const getArchetypeOrder = (archetype?: SkillSummary['archetype']): number => {
  switch (archetype) {
    case 'regular':
      return 0;
    case 'browser':
      return 1;
    case 'marketing':
      return 2;
    case 'email_labels':
      return 3;
    default:
      return 4;
  }
};

const getArchetypeLabel = (skill: SkillSummary): string => {
  switch (inferSkillArchetype(skill)) {
    case 'browser':
      return 'Browser';
    case 'marketing':
      return 'Marketing';
    case 'email_labels':
      return 'Email Labels';
    case 'regular':
      return 'Regular';
    default:
      return 'General';
  }
};

const getSkillSortScore = (skill: SkillSummary): number => {
  let score = 0;
  if ((skill.slash_commands?.length || 0) > 0) score += 100;
  if (skill.force_inject) score += 25;
  if (!skill.available_only) score += 10;
  return score;
};

export const ChatInput = ({
  value,
  onChange,
  onSubmit,
  disabled = false,
  placeholder = 'The work is mysterious and important...',
  inputRef,
  voiceButton,
  modelPicker,
  thinkingLevelPicker,
  webProviderPicker,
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
  contacts = [],
  controlMode = 'none',
  onControlModeChange,
  browserConnected = false,
  queuedSkills = [],
  onQueueSkill,
  onRemoveQueuedSkill,
  onClearQueuedSkills,
  slashSkills = [],
}: ChatInputProps) => {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const actualRef = inputRef || textareaRef;
  const formRef = useRef<HTMLFormElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [isFocused, setIsFocused] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [brainMenuOpen, setBrainMenuOpen] = useState(false);
  const [menuPosition, setMenuPosition] = useState<{ left: number; bottom: number } | null>(null);
  const [brainMenuPosition, setBrainMenuPosition] = useState<{ left: number; bottom: number } | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const brainMenuRef = useRef<HTMLDivElement>(null);
  const brainButtonRef = useRef<HTMLButtonElement>(null);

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

  const getFloatingMenuAnchor = () => {
    const inputRect = actualRef.current?.getBoundingClientRect();
    const formRect = formRef.current?.getBoundingClientRect();
    if (!inputRect) return null;

    return {
      left: inputRect.left,
      width: Math.min(400, inputRect.width),
      bottom: window.innerHeight - (formRect?.top ?? inputRect.top) + 10,
    };
  };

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

  // Build slash commands array
  const slashCommands: SlashCommand[] = [...slashSkills]
    .sort((a, b) => {
      const archetypeDiff = getArchetypeOrder(inferSkillArchetype(a)) - getArchetypeOrder(inferSkillArchetype(b));
      if (archetypeDiff !== 0) return archetypeDiff;
      const usefulnessDiff = getSkillSortScore(b) - getSkillSortScore(a);
      if (usefulnessDiff !== 0) return usefulnessDiff;
      return a.name.localeCompare(b.name);
    })
    .map((skill) => ({
      id: `skill-${skill.name}`,
      label: getSlashCommandLabel(skill),
      description: skill.description,
      keywords: [
        skill.name,
        skill.description,
        getArchetypeLabel(skill),
        ...(skill.slash_commands || []),
      ],
      meta: getArchetypeLabel(skill),
      action: () => { onQueueSkill?.(skill); },
      isActive: queuedSkills.some((queued) => queued.name === skill.name),
      skill,
    }));

  // Filter commands based on slash input
  const filteredCommands = slashCommands.filter(cmd =>
    [cmd.label, cmd.description || '', ...(cmd.keywords || [])]
      .join(' ')
      .toLowerCase()
      .includes(slashFilter.toLowerCase())
  );

  const groupedFilteredCommands = filteredCommands.reduce<Array<{ category: string; commands: SlashCommand[] }>>((groups, command) => {
    const category = command.meta || 'general';
    const existing = groups.find((group) => group.category === category);
    if (existing) {
      existing.commands.push(command);
    } else {
      groups.push({ category, commands: [command] });
    }
    return groups;
  }, []);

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
    if (slashMenuOpen) {
      if (filteredCommands.length > 0 && e.key === 'ArrowDown') {
        e.preventDefault();
        setSlashMenuIndex(prev => (prev + 1) % filteredCommands.length);
        return;
      }
      if (filteredCommands.length > 0 && e.key === 'ArrowUp') {
        e.preventDefault();
        setSlashMenuIndex(prev => (prev - 1 + filteredCommands.length) % filteredCommands.length);
        return;
      }
      if (filteredCommands.length > 0 && (e.key === 'Enter' || e.key === 'Tab')) {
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
    nanoBananaEnabled ||
    veoEnabled ||
    sora2Enabled ||
    deepResearchEnabled ||
    deepResearchV2Active ||
    reasoningEnabled ||
    controlMode !== 'none';

  const showStatusRow = hasStatusIndicators;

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
    <form ref={formRef} onSubmit={handleSubmit} className="chat-input-form">
      {/* Hidden file input */}
      <input
        type="file"
        ref={fileInputRef}
        onChange={handleFileChange}
        style={{ display: 'none' }}
        multiple
      />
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
              className={`chat-input-menu-item ${reasoningEnabled ? 'active reasoning-active' : ''}`}
            >
              <Link size={14} />
              <span>Enable Reasoning</span>
              {reasoningEnabled && (
                <svg
                  className="chat-input-menu-check reasoning-active"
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
      {slashMenuOpen && actualRef.current && getFloatingMenuAnchor() && createPortal(
        <div
          className="slash-command-menu"
          ref={slashMenuRef}
          style={{
            position: 'fixed',
            left: getFloatingMenuAnchor()!.left,
            bottom: getFloatingMenuAnchor()!.bottom,
            width: getFloatingMenuAnchor()!.width,
          }}
        >
          {filteredCommands.length === 0 ? (
            <div className="slash-command-empty">
              {slashCommands.length === 0 ? 'No skills are available yet. Add skills from the Skills panel.' : 'No skills match that filter.'}
            </div>
          ) : groupedFilteredCommands.map((group) => (
            <div key={group.category} className="slash-command-group">
              <div className="slash-command-group-title">{group.category}</div>
              {group.commands.map((cmd) => {
                const index = filteredCommands.findIndex((candidate) => candidate.id === cmd.id);
                return (
                  <button
                    key={cmd.id}
                    type="button"
                    className={`slash-command-item ${index === slashMenuIndex ? 'selected' : ''} ${cmd.isActive ? 'active' : ''}`}
                    onClick={() => selectSlashCommand(cmd)}
                    onMouseEnter={() => setSlashMenuIndex(index)}
                  >
                    <span className="slash-command-text">
                      <span className="slash-command-label">{cmd.label}</span>
                      {cmd.description ? <span className="slash-command-description">{cmd.description}</span> : null}
                    </span>
                    {cmd.meta ? <span className="slash-command-meta">{cmd.meta}</span> : null}
                  </button>
                );
              })}
            </div>
          ))}
        </div>,
        document.body
      )}
      {/* @ Mention Menu */}
      {mentionMenuOpen && actualRef.current && getFloatingMenuAnchor() && createPortal(
        <div
          className="mention-menu"
          ref={mentionMenuRef}
          style={{
            position: 'fixed',
            left: getFloatingMenuAnchor()!.left,
            bottom: getFloatingMenuAnchor()!.bottom,
            width: Math.min(300, getFloatingMenuAnchor()!.width),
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
        {queuedSkills.length > 0 && (
          <div className="chat-input-queued-skills" aria-label="Skills queued for next message">
            {queuedSkills.length > 1 ? (
              <div className="chat-input-queued-skills-header">
                <span className="chat-input-queued-skills-title">
                  <CheckCircle2 size={12} />
                  <span>Queued for next message</span>
                </span>
                {onClearQueuedSkills ? (
                  <button
                    type="button"
                    className="chat-input-queued-skills-clear"
                    onClick={onClearQueuedSkills}
                  >
                    Clear all
                  </button>
                ) : null}
              </div>
            ) : null}
            <div className="chat-input-queued-skills-list">
              {queuedSkills.map((skill) => (
                <div key={skill.name} className="chat-input-skill-chip" title={skill.description}>
                  <span className="chat-input-skill-chip-label">Skill Ready</span>
                  <span className="chat-input-skill-chip-name">{skill.name}</span>
                  {onRemoveQueuedSkill ? (
                    <button
                      type="button"
                      className="chat-input-skill-chip-remove"
                      onClick={() => onRemoveQueuedSkill(skill.name)}
                      aria-label={`Remove queued skill ${skill.name}`}
                    >
                      x
                    </button>
                  ) : null}
                </div>
              ))}
            </div>
          </div>
        )}

        {attachments.length > 0 && (
          <div className="chat-input-attachments-preview" aria-label="Attached files">
            {attachments.map((file) => {
              const isUploading = file.status === 'uploading';
              const isError = file.status === 'error';

              return (
                <div
                  key={file.id}
                  className={`chat-input-attachment-chip ${isUploading ? 'uploading' : ''} ${isError ? 'error' : ''}`}
                  title={file.filename}
                >
                  <Paperclip size={13} className="chat-input-attachment-icon" />
                  <div className="chat-input-attachment-content">
                    <span className="chat-input-attachment-name">{truncateFilename(file.filename, 34)}</span>
                    <span className={`chat-input-attachment-meta ${isError ? 'error' : ''}`}>
                      {formatFileSize(file.fileSizeBytes)}
                      {isUploading && ' • Uploading...'}
                      {isError && ' • Upload failed'}
                    </span>
                  </div>
                  {onRemoveAttachment && !isUploading && (
                    <button
                      type="button"
                      className="chat-input-attachment-remove"
                      onClick={() => onRemoveAttachment(file.id)}
                      aria-label={`Remove ${file.filename}`}
                    >
                      x
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        )}

        <div className="chat-input-main-row">
          <div className="chat-input-main-left">
            <button
              ref={buttonRef}
              type="button"
              onClick={() => setMenuOpen(!menuOpen)}
              className={`chat-input-plus-button ${nanoBananaEnabled || veoEnabled || sora2Enabled || attachments.length > 0 || controlMode !== 'none' ? 'has-active' : ''}`}
              title="Options"
            >
              <Plus size={14} />
            </button>
            <button
              ref={brainButtonRef}
              type="button"
              onClick={() => setBrainMenuOpen(!brainMenuOpen)}
              className={`chat-input-brain-button ${reasoningEnabled || deepResearchEnabled || deepResearchV2Active ? 'has-active' : ''} ${reasoningEnabled ? 'reasoning-active' : ''}`}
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
          </div>
        )}
        {(modelPicker || thinkingLevelPicker || webProviderPicker) && (
          <div className="chat-input-bottom-bar">
            {modelPicker && (
              <div className="chat-input-model-slot">
                {modelPicker}
              </div>
            )}
            {thinkingLevelPicker && (
              <div className="chat-input-model-slot">
                {thinkingLevelPicker}
              </div>
            )}
            {webProviderPicker && (
              <div className="chat-input-model-slot">
                {webProviderPicker}
              </div>
            )}
          </div>
        )}
      </div>
    </form>
  );
};
