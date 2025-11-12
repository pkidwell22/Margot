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

