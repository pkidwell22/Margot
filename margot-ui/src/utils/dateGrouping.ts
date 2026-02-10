import { Conversation, GroupedConversations } from '../types';

/**
 * Group conversations by date ranges, with pinned conversations in their own section
 * @param conversations - Array of conversations to group
 * @returns Grouped conversations by date, with pinned at the top
 */
export function groupConversationsByDate(conversations: Conversation[]): GroupedConversations {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const yesterday = new Date(today);
  yesterday.setDate(yesterday.getDate() - 1);
  const lastWeek = new Date(today);
  lastWeek.setDate(lastWeek.getDate() - 7);
  const lastMonth = new Date(today);
  lastMonth.setDate(lastMonth.getDate() - 30);

  const grouped: GroupedConversations = {
    pinned: [],
    today: [],
    yesterday: [],
    lastWeek: [],
    lastMonth: [],
    older: [],
  };

  conversations.forEach((conversation) => {
    // Pinned conversations go to their own section at the top
    if (conversation.is_pinned) {
      grouped.pinned.push(conversation);
      return;
    }

    const messageDate = new Date(conversation.last_message_at);

    if (messageDate >= today) {
      grouped.today.push(conversation);
    } else if (messageDate >= yesterday) {
      grouped.yesterday.push(conversation);
    } else if (messageDate >= lastWeek) {
      grouped.lastWeek.push(conversation);
    } else if (messageDate >= lastMonth) {
      grouped.lastMonth.push(conversation);
    } else {
      grouped.older.push(conversation);
    }
  });

  // Pinned conversations honor explicit pin_order first, then recency.
  grouped.pinned.sort((a, b) => {
    const aOrder = a.pin_order;
    const bOrder = b.pin_order;

    if (aOrder !== null && bOrder !== null && aOrder !== bOrder) {
      return aOrder - bOrder;
    }
    if (aOrder !== null && bOrder === null) {
      return -1;
    }
    if (aOrder === null && bOrder !== null) {
      return 1;
    }

    return new Date(b.last_message_at).getTime() - new Date(a.last_message_at).getTime();
  });

  return grouped;
}

/**
 * Format a relative timestamp (e.g., "2h ago", "3d ago")
 * @param dateString - ISO date string
 * @returns Formatted relative time string
 */
export function formatRelativeTime(dateString: string): string {
  const date = new Date(dateString);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffSecs = Math.floor(diffMs / 1000);
  const diffMins = Math.floor(diffSecs / 60);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffSecs < 60) {
    return 'just now';
  } else if (diffMins < 60) {
    return `${diffMins}m ago`;
  } else if (diffHours < 24) {
    return `${diffHours}h ago`;
  } else if (diffDays < 7) {
    return `${diffDays}d ago`;
  } else if (diffDays < 30) {
    const weeks = Math.floor(diffDays / 7);
    return `${weeks}w ago`;
  } else {
    const months = Math.floor(diffDays / 30);
    return `${months}mo ago`;
  }
}
