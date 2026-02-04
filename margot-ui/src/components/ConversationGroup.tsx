import { Conversation } from '../types';
import { ConversationItem } from './ConversationItem';

export interface ConversationGroupProps {
  title: string;
  conversations: Conversation[];
  currentId: string | null;
  recordingConversationId?: string | null;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  onPin: (id: string) => void;
  onEdit: (id: string) => void;
  onExport?: (id: string) => void;
}

export function ConversationGroup({
  title,
  conversations,
  currentId,
  recordingConversationId,
  onSelect,
  onDelete,
  onPin,
  onEdit,
  onExport,
}: ConversationGroupProps) {
  if (conversations.length === 0) {
    return null;
  }

  return (
    <div className="conversation-group">
      {/* Section header */}
      <div className="conversation-group-header">
        {title}
      </div>

      {/* Conversation items */}
      <div className="conversation-group-items">
        {conversations.map((conversation) => (
          <ConversationItem
            key={conversation.id}
            conversation={conversation}
            isSelected={conversation.id === currentId}
            isRecording={conversation.id === recordingConversationId}
            onSelect={() => onSelect(conversation.id)}
            onDelete={() => onDelete(conversation.id)}
            onPin={() => onPin(conversation.id)}
            onEdit={() => onEdit(conversation.id)}
            onExport={onExport ? () => onExport(conversation.id) : undefined}
          />
        ))}
      </div>
    </div>
  );
}
