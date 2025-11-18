export interface SearchResult {
  title: string;
  url: string;
  snippet: string;
}

export interface Message {
  role: 'user' | 'assistant';
  content: string;
  searchResults?: SearchResult[];
  searchQuery?: string;
  isSearching?: boolean;
  searchError?: string;
  timestamp?: Date;
}

// Conversation types for chat history
export interface Conversation {
  id: string;
  title: string;
  preview_text: string | null;
  is_pinned: boolean;
  last_message_at: string;
  message_count: number;
  created_at: string;
}

export interface ConversationListResponse {
  conversations: Conversation[];
  total: number;
  page: number;
  limit: number;
  has_more: boolean;
}

export interface GroupedConversations {
  today: Conversation[];
  yesterday: Conversation[];
  lastWeek: Conversation[];
  lastMonth: Conversation[];
  older: Conversation[];
}

