import { useState, useEffect, useCallback } from 'react';
import { Conversation } from '../types';
import {
  fetchConversations,
  updateConversation,
  deleteConversation as apiDeleteConversation,
  exportConversation as apiExportConversation,
} from '../services/conversationsApi';

interface UseConversationsOptions {
  onSuccess?: (message: string) => void;
  onError?: (message: string) => void;
}

export function useConversations(
  _currentConversationId: string | null,
  options?: UseConversationsOptions
) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Load conversations
  const loadConversations = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const response = await fetchConversations(1, 50, 'recent', false);
      setConversations(response.conversations);
    } catch (err) {
      // Only log errors in development
      if (import.meta.env.DEV) {
        console.error('Failed to load conversations:', err);
      }
      const errorMessage = err instanceof Error ? err.message : 'Failed to load conversations';
      setError(errorMessage);
      options?.onError?.(errorMessage);
    } finally {
      setLoading(false);
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Load conversations on mount
  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  // Pin/unpin conversation with optimistic update
  const togglePin = useCallback(
    async (conversationId: string) => {
      const conversation = conversations.find((c) => c.id === conversationId);
      if (!conversation) return;

      // Optimistic update
      const optimisticUpdate = { ...conversation, is_pinned: !conversation.is_pinned };
      setConversations((prev) =>
        prev.map((c) => (c.id === conversationId ? optimisticUpdate : c))
      );

      try {
        const updated = await updateConversation(conversationId, {
          is_pinned: !conversation.is_pinned,
        });

        // Update with server response
        setConversations((prev) =>
          prev.map((c) => (c.id === conversationId ? updated : c))
        );

        options?.onSuccess?.(
          updated.is_pinned ? 'Conversation pinned' : 'Conversation unpinned'
        );
      } catch (err) {
        // Rollback on error
        setConversations((prev) =>
          prev.map((c) => (c.id === conversationId ? conversation : c))
        );

        if (import.meta.env.DEV) {
          console.error('Failed to toggle pin:', err);
        }
        const errorMessage = err instanceof Error ? err.message : 'Failed to update conversation';
        setError(errorMessage);
        options?.onError?.(errorMessage);
      }
    },
    [conversations] // eslint-disable-line react-hooks/exhaustive-deps
  );

  // Delete conversation with optimistic update
  const deleteConversation = useCallback(
    async (conversationId: string) => {
      const conversation = conversations.find((c) => c.id === conversationId);
      if (!conversation) return;

      // Optimistic update
      setConversations((prev) => prev.filter((c) => c.id !== conversationId));

      try {
        await apiDeleteConversation(conversationId);
        options?.onSuccess?.('Conversation deleted');
      } catch (err) {
        // Rollback on error
        setConversations((prev) => {
          const exists = prev.find((c) => c.id === conversationId);
          if (!exists) {
            return [...prev, conversation].sort(
              (a, b) => new Date(b.last_message_at).getTime() - new Date(a.last_message_at).getTime()
            );
          }
          return prev;
        });

        if (import.meta.env.DEV) {
          console.error('Failed to delete conversation:', err);
        }
        const errorMessage = err instanceof Error ? err.message : 'Failed to delete conversation';
        setError(errorMessage);
        options?.onError?.(errorMessage);
      }
    },
    [conversations] // eslint-disable-line react-hooks/exhaustive-deps
  );

  // Edit conversation title with optimistic update
  const editTitle = useCallback(
    async (conversationId: string, newTitle: string) => {
      const conversation = conversations.find((c) => c.id === conversationId);
      if (!conversation) return;

      // Optimistic update
      const optimisticUpdate = { ...conversation, title: newTitle };
      setConversations((prev) =>
        prev.map((c) => (c.id === conversationId ? optimisticUpdate : c))
      );

      try {
        const updated = await updateConversation(conversationId, { title: newTitle });

        // Update with server response
        setConversations((prev) =>
          prev.map((c) => (c.id === conversationId ? updated : c))
        );

        options?.onSuccess?.('Title updated');
      } catch (err) {
        // Rollback on error
        setConversations((prev) =>
          prev.map((c) => (c.id === conversationId ? conversation : c))
        );

        if (import.meta.env.DEV) {
          console.error('Failed to update title:', err);
        }
        const errorMessage = err instanceof Error ? err.message : 'Failed to update title';
        setError(errorMessage);
        options?.onError?.(errorMessage);
      }
    },
    [conversations] // eslint-disable-line react-hooks/exhaustive-deps
  );

  // Export conversation
  const exportConversation = useCallback(
    async (conversationId: string, format: 'json' | 'markdown' = 'json') => {
      try {
        await apiExportConversation(conversationId, format);
        options?.onSuccess?.(
          `Conversation exported as ${format === 'json' ? 'JSON' : 'Markdown'}`
        );
      } catch (err) {
        if (import.meta.env.DEV) {
          console.error('Failed to export conversation:', err);
        }
        const errorMessage = err instanceof Error ? err.message : 'Failed to export conversation';
        setError(errorMessage);
        options?.onError?.(errorMessage);
      }
    },
    [] // eslint-disable-line react-hooks/exhaustive-deps
  );

  // Refresh conversations (e.g., after creating new conversation)
  const refresh = useCallback(() => {
    loadConversations();
  }, [loadConversations]);

  return {
    conversations,
    loading,
    error,
    togglePin,
    deleteConversation,
    editTitle,
    exportConversation,
    refresh,
  };
}
