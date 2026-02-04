import { Conversation } from '../types';
import { groupConversationsByDate } from '../utils/dateGrouping';
import { ConversationGroup } from './ConversationGroup';
import { ConversationEmptyState } from './ConversationEmptyState';

export interface ConversationListProps {
  conversations: Conversation[];
  currentId: string | null;
  recordingConversationId?: string | null;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  onPin: (id: string) => void;
  onEdit: (id: string) => void;
  onExport?: (id: string) => void;
  loading: boolean;
  error?: Error | null;
  onRetry?: () => void;
  isSearching?: boolean;
}

export function ConversationList({
  conversations,
  currentId,
  recordingConversationId,
  onSelect,
  onDelete,
  onPin,
  onEdit,
  onExport,
  loading,
  error,
  onRetry,
  isSearching = false,
}: ConversationListProps) {
  // Loading state
  if (loading) {
    return (
      <div className="conversation-list-loading" role="status" aria-label="Loading conversations">
        {[1, 2, 3, 4, 5].map((i) => (
          <div key={i} className="conversation-skeleton">
            <div className="conversation-skeleton-title" />
            <div className="conversation-skeleton-preview" />
            <div className="conversation-skeleton-meta" />
          </div>
        ))}
      </div>
    );
  }

  // Error state
  if (error) {
    return (
      <ConversationEmptyState
        type="error"
        error={error}
        action={
          onRetry
            ? {
                label: 'Try Again',
                onClick: onRetry,
              }
            : undefined
        }
      />
    );
  }

  // Empty state - different messages for search vs no conversations
  if (conversations.length === 0) {
    return (
      <ConversationEmptyState
        type={isSearching ? 'no-results' : 'no-conversations'}
      />
    );
  }

  // Group conversations by date (with pinned separated)
  const grouped = groupConversationsByDate(conversations);

  return (
    <div className="conversation-list">
      <ConversationGroup
        title="Today"
        conversations={grouped.today}
        currentId={currentId}
        recordingConversationId={recordingConversationId}
        onSelect={onSelect}
        onDelete={onDelete}
        onPin={onPin}
        onEdit={onEdit}
        onExport={onExport}
      />
      <ConversationGroup
        title="Pinned"
        conversations={grouped.pinned}
        currentId={currentId}
        recordingConversationId={recordingConversationId}
        onSelect={onSelect}
        onDelete={onDelete}
        onPin={onPin}
        onEdit={onEdit}
        onExport={onExport}
      />
      <ConversationGroup
        title="Yesterday"
        conversations={grouped.yesterday}
        currentId={currentId}
        recordingConversationId={recordingConversationId}
        onSelect={onSelect}
        onDelete={onDelete}
        onPin={onPin}
        onEdit={onEdit}
        onExport={onExport}
      />
      <ConversationGroup
        title="Last 7 days"
        conversations={grouped.lastWeek}
        currentId={currentId}
        recordingConversationId={recordingConversationId}
        onSelect={onSelect}
        onDelete={onDelete}
        onPin={onPin}
        onEdit={onEdit}
        onExport={onExport}
      />
      <ConversationGroup
        title="Last 30 days"
        conversations={grouped.lastMonth}
        currentId={currentId}
        recordingConversationId={recordingConversationId}
        onSelect={onSelect}
        onDelete={onDelete}
        onPin={onPin}
        onEdit={onEdit}
        onExport={onExport}
      />
      <ConversationGroup
        title="Older"
        conversations={grouped.older}
        currentId={currentId}
        recordingConversationId={recordingConversationId}
        onSelect={onSelect}
        onDelete={onDelete}
        onPin={onPin}
        onEdit={onEdit}
        onExport={onExport}
      />
    </div>
  );
}
