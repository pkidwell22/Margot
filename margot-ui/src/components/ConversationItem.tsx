import { Conversation } from '../types';
import { formatRelativeTime } from '../utils/dateGrouping';
import { ConversationMenu } from './ConversationMenu';

export interface ConversationItemProps {
  conversation: Conversation;
  isSelected: boolean;
  isSelectMode?: boolean;
  isChecked?: boolean;
  isRecording?: boolean;
  onSelect: () => void;
  onToggleSelect?: (shiftKey: boolean) => void;
  onDelete: () => void;
  onPin: () => void;
  onEdit: () => void;
  onExport?: () => void;
  canMoveUp?: boolean;
  canMoveDown?: boolean;
  onMoveUp?: () => void;
  onMoveDown?: () => void;
  showDragHandle?: boolean;
  dragHandleProps?: React.HTMLAttributes<HTMLButtonElement>;
  isDragging?: boolean;
  tabIndex?: number;
  focusIndex?: number;
  onFocus?: () => void;
  onNavigateKeyDown?: (event: React.KeyboardEvent<HTMLDivElement>) => void;
}

function displayConversationTitle(title?: string | null): string {
  const normalized = title || 'New Conversation';
  const browserPrefix = normalized.match(/^\[BROWSER CONTROL[^\]]*\]\s*/i);
  if (browserPrefix) {
    return normalized.slice(browserPrefix[0].length) || 'Browser Control';
  }
  return normalized;
}

function isBrowserConversation(title?: string | null): boolean {
  return /^[\[]BROWSER CONTROL/i.test(title || '');
}

export function ConversationItem({
  conversation,
  isSelected,
  isSelectMode = false,
  isChecked = false,
  isRecording,
  onSelect,
  onToggleSelect,
  onDelete,
  onPin,
  onEdit,
  onExport,
  canMoveUp,
  canMoveDown,
  onMoveUp,
  onMoveDown,
  showDragHandle = false,
  dragHandleProps,
  isDragging = false,
  tabIndex = 0,
  focusIndex,
  onFocus,
  onNavigateKeyDown,
}: ConversationItemProps) {
  const handleRowClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (isSelectMode) {
      e.preventDefault();
      onToggleSelect?.(e.shiftKey);
      return;
    }

    onSelect();
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    onNavigateKeyDown?.(e);
    if (e.defaultPrevented) {
      return;
    }

    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      if (isSelectMode) {
        onToggleSelect?.(e.shiftKey);
      } else {
        onSelect();
      }
    }
  };

  const title = displayConversationTitle(conversation.title);
  const browserConversation = isBrowserConversation(conversation.title);

  return (
    <div
      className={`conversation-item ${isSelected ? 'conversation-item-selected' : ''} ${isDragging ? 'conversation-item-dragging' : ''} ${isSelectMode ? 'conversation-item-select-mode' : ''} ${isChecked ? 'conversation-item-checked' : ''}`}
      onClick={handleRowClick}
      onKeyDown={handleKeyDown}
      onFocus={onFocus}
      role="button"
      tabIndex={tabIndex}
      data-focus-index={focusIndex}
      aria-label={`${title}, ${conversation.message_count} messages, ${formatRelativeTime(conversation.last_message_at)}${conversation.is_pinned ? ', pinned' : ''}`}
      aria-selected={isSelected}
    >
      {isSelectMode && (
        <button
          type="button"
          className={`conversation-select-checkbox ${isChecked ? 'conversation-select-checkbox-checked' : ''}`}
          onClick={(event) => {
            event.preventDefault();
            event.stopPropagation();
            onToggleSelect?.(event.shiftKey);
          }}
          tabIndex={-1}
          aria-label={isChecked ? 'Deselect conversation' : 'Select conversation'}
          aria-pressed={isChecked}
        >
          {isChecked ? '✓' : ''}
        </button>
      )}

      {!isSelectMode && showDragHandle && dragHandleProps && (
        <button
          type="button"
          className="conversation-drag-handle"
          {...dragHandleProps}
          aria-label="Drag to reorder pinned conversation"
          tabIndex={-1}
          onClick={(event) => {
            event.preventDefault();
            event.stopPropagation();
          }}
          onPointerDown={(event) => {
            event.stopPropagation();
            dragHandleProps.onPointerDown?.(event);
          }}
          onKeyDown={(event) => {
            event.stopPropagation();
            dragHandleProps.onKeyDown?.(event);
          }}
          onMouseDown={(event) => {
            event.stopPropagation();
            dragHandleProps.onMouseDown?.(event);
          }}
          onTouchStart={(event) => {
            event.stopPropagation();
            dragHandleProps.onTouchStart?.(event);
          }}
        >
          <span aria-hidden="true">⋮⋮</span>
        </button>
      )}

      <div className="conversation-item-content">
        <div className="conversation-item-title">
          <span className="conversation-item-title-text">{title}</span>
          {browserConversation && (
            <svg className="conversation-item-browser-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="10" />
              <path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20" />
              <path d="M2 12h20" />
            </svg>
          )}
          {isRecording && <span className="conversation-recording-dot" />}
        </div>
      </div>

      {!isSelectMode && (
        <ConversationMenu
          isPinned={conversation.is_pinned}
          onPin={onPin}
          onEdit={onEdit}
          onExport={onExport}
          canMoveUp={canMoveUp}
          canMoveDown={canMoveDown}
          onMoveUp={onMoveUp}
          onMoveDown={onMoveDown}
          onDelete={onDelete}
        />
      )}
    </div>
  );
}
