import { useState } from 'react';
import { Conversation } from '../types';
import { formatRelativeTime } from '../utils/dateGrouping';

export interface ConversationItemProps {
  conversation: Conversation;
  isSelected: boolean;
  onSelect: () => void;
  onDelete: () => void;
  onPin: () => void;
  onEdit: () => void;
  onExport?: () => void;
}

export function ConversationItem({
  conversation,
  isSelected,
  onSelect,
  onDelete,
  onPin,
  onEdit,
  onExport,
}: ConversationItemProps) {
  const [showActions, setShowActions] = useState(false);

  const handleDelete = (e: React.MouseEvent) => {
    e.stopPropagation();
    onDelete();
  };

  const handlePin = (e: React.MouseEvent) => {
    e.stopPropagation();
    onPin();
  };

  const handleEdit = (e: React.MouseEvent) => {
    e.stopPropagation();
    onEdit();
  };

  const handleExport = (e: React.MouseEvent) => {
    e.stopPropagation();
    onExport?.();
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onSelect();
    }
  };

  return (
    <div
      className={`conversation-item ${isSelected ? 'conversation-item-selected' : ''}`}
      onClick={onSelect}
      onKeyDown={handleKeyDown}
      onMouseEnter={() => setShowActions(true)}
      onMouseLeave={() => setShowActions(false)}
      role="button"
      tabIndex={0}
      aria-label={`${conversation.title || 'New Conversation'}, ${conversation.message_count} messages, ${formatRelativeTime(conversation.last_message_at)}${conversation.is_pinned ? ', pinned' : ''}`}
      aria-selected={isSelected}
    >
      {/* Pin indicator */}
      {conversation.is_pinned && (
        <div className="conversation-pin-indicator" title="Pinned">
          Pinned
        </div>
      )}

      {/* Main content */}
      <div className="conversation-item-content">
        {/* Title */}
        <div className="conversation-item-title">
          {conversation.title || 'New Conversation'}
        </div>

        {/* Preview text */}
        {conversation.preview_text && (
          <div className="conversation-item-preview">
            {conversation.preview_text}
          </div>
        )}

        {/* Metadata row */}
        <div className="conversation-item-meta">
          <span className="conversation-item-timestamp">
            {formatRelativeTime(conversation.last_message_at)}
          </span>
          <span className="conversation-item-message-count">
            {conversation.message_count} {conversation.message_count === 1 ? 'message' : 'messages'}
          </span>
        </div>
      </div>

      {/* Hover actions */}
      {showActions && !isSelected && (
        <div className="conversation-item-actions" role="group" aria-label="Conversation actions">
          <button
            className="conversation-action-button"
            onClick={handlePin}
            title={conversation.is_pinned ? 'Unpin' : 'Pin'}
            aria-label={conversation.is_pinned ? 'Unpin conversation' : 'Pin conversation'}
          >
            {conversation.is_pinned ? 'Unpin' : 'Pin'}
          </button>
          <button
            className="conversation-action-button"
            onClick={handleEdit}
            title="Edit title"
            aria-label="Edit conversation title"
          >
            Edit
          </button>
          {onExport && (
            <button
              className="conversation-action-button"
              onClick={handleExport}
              title="Export"
              aria-label="Export conversation"
            >
              Export
            </button>
          )}
          <button
            className="conversation-action-button conversation-action-delete"
            onClick={handleDelete}
            title="Delete"
            aria-label="Delete conversation"
          >
            Delete
          </button>
        </div>
      )}
    </div>
  );
}
