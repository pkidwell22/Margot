import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Conversation } from '../types';
import { formatRelativeTime } from '../utils/dateGrouping';
import { ConversationMenu } from './ConversationMenu';

const HOVER_PREVIEW_DELAY_MS = 180;

function formatPreviewText(value?: string | null): string | null {
  if (!value) {
    return null;
  }

  const normalized = value
    .replace(/\/Users\/[^/]+/g, '~')
    .replace(/\s+/g, ' ')
    .trim();

  if (!normalized) {
    return null;
  }

  return normalized.length > 220 ? `${normalized.slice(0, 217)}...` : normalized;
}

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
  const rowRef = useRef<HTMLDivElement | null>(null);
  const hoverTimeoutRef = useRef<number | null>(null);
  const [showPreview, setShowPreview] = useState(false);

  const clearHoverTimeout = () => {
    if (hoverTimeoutRef.current != null) {
      window.clearTimeout(hoverTimeoutRef.current);
      hoverTimeoutRef.current = null;
    }
  };

  const openPreview = () => {
    clearHoverTimeout();
    hoverTimeoutRef.current = window.setTimeout(() => {
      setShowPreview(true);
      hoverTimeoutRef.current = null;
    }, HOVER_PREVIEW_DELAY_MS);
  };

  const closePreview = () => {
    clearHoverTimeout();
    setShowPreview(false);
  };

  useEffect(() => () => clearHoverTimeout(), []);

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
  const previewText = formatPreviewText(conversation.preview_text);
  const statusLabel = conversation.status ? conversation.status.replace('_', ' ') : null;
  const shouldShowPreview = Boolean(previewText || statusLabel);
  const previewPosition = useMemo(() => {
    if (!showPreview || !rowRef.current) {
      return null;
    }

    const rect = rowRef.current.getBoundingClientRect();
    const cardWidth = 320;
    const cardHeight = 160;
    const gap = 12;
    const viewportWidth = window.innerWidth;
    const viewportHeight = window.innerHeight;
    const placeLeft = rect.right + gap + cardWidth > viewportWidth - 16;
    const left = placeLeft
      ? Math.max(16, rect.left - cardWidth - gap)
      : Math.min(rect.right + gap, viewportWidth - cardWidth - 16);
    const top = Math.min(
      Math.max(rect.top + rect.height / 2 - cardHeight / 2, 16),
      viewportHeight - cardHeight - 16,
    );

    return { left, top, width: cardWidth };
  }, [showPreview]);

  return (
    <>
      <div
        ref={rowRef}
        className={`conversation-item ${isSelected ? 'conversation-item-selected' : ''} ${isDragging ? 'conversation-item-dragging' : ''} ${isSelectMode ? 'conversation-item-select-mode' : ''} ${isChecked ? 'conversation-item-checked' : ''}`}
        onClick={handleRowClick}
        onKeyDown={handleKeyDown}
        onFocus={(event) => {
          onFocus?.();
          if (!isSelectMode && shouldShowPreview && event.currentTarget === event.target) {
            openPreview();
          }
        }}
        onBlur={closePreview}
        onMouseEnter={() => {
          if (!isSelectMode && shouldShowPreview) {
            openPreview();
          }
        }}
        onMouseLeave={closePreview}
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

      {showPreview && previewPosition && shouldShowPreview && createPortal(
        <div
          className="conversation-hover-card"
          style={{ left: `${previewPosition.left}px`, top: `${previewPosition.top}px`, width: `${previewPosition.width}px` }}
          aria-hidden="true"
        >
          <div className="conversation-hover-card-title">{title}</div>
          <div className="conversation-hover-card-meta">
            {statusLabel && <span className={`conversation-hover-card-status conversation-hover-card-status-${conversation.status}`}>{statusLabel}</span>}
            <span>{formatRelativeTime(conversation.last_message_at)}</span>
            <span>{conversation.message_count} messages</span>
          </div>
          {previewText && <div className="conversation-hover-card-body">{previewText}</div>}
        </div>,
        document.body,
      )}
    </>
  );
}
