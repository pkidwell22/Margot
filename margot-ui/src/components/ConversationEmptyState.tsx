export interface ConversationEmptyStateProps {
  type: 'no-conversations' | 'no-results' | 'error';
  title?: string;
  message?: string;
  action?: {
    label: string;
    onClick: () => void;
  };
  error?: Error;
}

/**
 * Empty state component for conversation list
 *
 * Displays different states based on type:
 * - no-conversations: Initial empty state
 * - no-results: No search results found
 * - error: Error occurred with retry option
 */
export function ConversationEmptyState({
  type,
  title,
  message,
  action,
  error,
}: ConversationEmptyStateProps) {
  // Default content based on type
  const getDefaultContent = () => {
    switch (type) {
      case 'no-conversations':
        return {
          title: title || 'No conversations yet',
          message: message || 'Start a new chat to begin',
        };
      case 'no-results':
        return {
          title: title || 'No conversations found',
          message: message || 'Try adjusting your search or filters',
        };
      case 'error':
        return {
          title: title || 'Something went wrong',
          message: message || error?.message || 'Failed to load conversations',
        };
      default:
        return {
          title: title || 'No conversations',
          message: message || '',
        };
    }
  };

  const content = getDefaultContent();

  return (
    <div className="conversation-empty-state" role="status" aria-live="polite">
      <div className="conversation-empty-state-title">{content.title}</div>
      <div className="conversation-empty-state-message">{content.message}</div>

      {action && (
        <button
          className="conversation-empty-state-button"
          onClick={action.onClick}
          aria-label={action.label}
        >
          {action.label}
        </button>
      )}
    </div>
  );
}
