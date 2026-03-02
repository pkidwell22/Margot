import { useState, useEffect } from 'react';
import { Conversation } from '../types';
import { searchConversations } from '../services/conversationsApi';
import { useDebounce } from './useDebounce';
import { logger } from '../utils/logger';

/**
 * Hook for searching conversations with debouncing
 */
export function useConversationSearch() {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<Conversation[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Debounce the search query (300ms)
  const debouncedQuery = useDebounce(query, 300);

  // Perform search when debounced query changes
  useEffect(() => {
    if (!debouncedQuery.trim()) {
      setResults([]);
      setIsSearching(false);
      return;
    }

    const performSearch = async () => {
      try {
        setIsSearching(true);
        setError(null);
        const searchResults = await searchConversations(debouncedQuery);
        setResults(searchResults);
      } catch (err) {
        // Only log errors in development
        if (import.meta.env.DEV) {
          logger.error('Search failed:', err);
        }
        setError(err instanceof Error ? err.message : 'Search failed');
        setResults([]);
      } finally {
        setIsSearching(false);
      }
    };

    performSearch();
  }, [debouncedQuery]);

  const clearSearch = () => {
    setQuery('');
    setResults([]);
    setError(null);
  };

  return {
    query,
    setQuery,
    results,
    isSearching,
    error,
    clearSearch,
    hasQuery: query.trim().length > 0,
  };
}
