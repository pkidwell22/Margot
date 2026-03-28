export interface SearchResult {
  title: string;
  url: string;
  snippet: string;
}

// Generated image from Nano Banana
export interface GeneratedImage {
  image_data: string;  // base64-encoded
  mime_type: string;
  resolution: string;
  aspect_ratio?: string;
  cost_estimate: number;
  metadata: Record<string, unknown>;
}

// Generated video from Veo 3.1
export interface GeneratedVideo {
  video_data: string;  // base64-encoded MP4
  mime_type: string;   // video/mp4
  duration: number;    // seconds (4, 6, or 8)
  resolution: string;  // 720p or 1080p
  aspect_ratio: string; // 16:9 or 9:16
  has_audio: boolean;  // Veo 3.1 generates audio natively
  cost_estimate: number;
  metadata: Record<string, unknown>;
}

// Search image from Firecrawl web search (URL-based, not base64)
export interface SearchImage {
  title: string;
  imageUrl: string;
  imageWidth?: number;
  imageHeight?: number;
  sourceUrl: string;
}

export interface Message {
  role: 'user' | 'assistant';
  content: string;
  model?: string;
  interrupted?: boolean;
  interruptionReason?: string;
  searchResults?: SearchResult[];
  searchQuery?: string;
  isSearching?: boolean;
  searchError?: string;
  timestamp?: Date;
  images?: GeneratedImage[];      // Nano Banana generated images (base64)
  searchImages?: SearchImage[];   // Web search images (URLs)
  video?: GeneratedVideo;         // Veo 3.1 generated video
  reasoningBlocks?: string[];     // Streamed reasoning steps from specialized responses
  toolCalls?: { id: string; name: string; result?: Record<string, unknown> }[];  // Streamed tool calls from specialized responses
  /** Backend-persisted rendering timeline from metadata.parts. */
  persistedParts?: import('./types/parts').AssistantPart[];
}

// Conversation types for chat history
export interface Conversation {
  id: string;
  title: string;
  preview_text: string | null;
  status?: 'running' | 'failed' | 'interrupted' | 'needs_input' | 'new' | null;
  is_pinned: boolean;
  pin_order: number | null;
  last_message_at: string;
  message_count: number;
  created_at: string;
  conversation_type: 'main' | 'coding' | 'image' | 'video' | 'research' | 'deep_research_v2';
  metadata?: Record<string, unknown>;
}

export interface ConversationListResponse {
  conversations: Conversation[];
  total: number;
  page: number;
  limit: number;
  has_more: boolean;
  next_cursor?: string | null;
}

export interface GroupedConversations {
  pinned: Conversation[];
  today: Conversation[];
  yesterday: Conversation[];
  lastWeek: Conversation[];
  lastMonth: Conversation[];
  older: Conversation[];
}

export interface AccordionState {
  [key: string]: boolean;
}

export interface MonthGroup {
  key: string;
  label: string;
  conversations: Conversation[];
  isAlwaysExpanded: boolean;
  defaultExpanded: boolean;
}

export interface GroupedConversationsByTime {
  pinned: Conversation[];
  today: MonthGroup;
  last7Days: MonthGroup;
  monthGroups: MonthGroup[];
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
