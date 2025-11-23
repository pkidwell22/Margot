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

// File attachment types
export interface FileAttachment {
  id: string;
  filename: string;
  mimeType: string;
  fileSizeBytes: number;
  previewText?: string;
  textContent?: string;
  status: 'uploading' | 'ready' | 'error';
  errorMessage?: string;
}

export interface FileUploadResponse {
  id: string;
  filename: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  text_content?: string;
  preview_text?: string;
  metadata: Record<string, unknown>;
  processing_status: string;
  created_at: string;
}

