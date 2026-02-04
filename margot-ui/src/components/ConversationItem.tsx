import { Conversation } from '../types';
import { formatRelativeTime } from '../utils/dateGrouping';
import { ConversationMenu } from './ConversationMenu';

export interface ConversationItemProps {
  conversation: Conversation;
  isSelected: boolean;
  isRecording?: boolean;
  onSelect: () => void;
  onDelete: () => void;
  onPin: () => void;
  onEdit: () => void;
  onExport?: () => void;
}

export function ConversationItem({
  conversation,
  isSelected,
  isRecording,
  onSelect,
  onDelete,
  onPin,
  onEdit,
  onExport,
}: ConversationItemProps) {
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
          {isRecording && <span className="conversation-recording-dot" />}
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

      {/* Three-dot menu */}
      <ConversationMenu
        isPinned={conversation.is_pinned}
        onPin={onPin}
        onEdit={onEdit}
        onExport={onExport}
        onDelete={onDelete}
      />
    </div>
  );
}
