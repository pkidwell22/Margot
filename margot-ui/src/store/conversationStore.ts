import { create } from 'zustand';
import { Conversation } from '../types';
import {
  fetchConversations,
  updateConversation,
  deleteConversation as apiDeleteConversation,
} from '../services/conversationsApi';

/**
 * Cache configuration
 */
const CACHE_TTL_MS = 5 * 60 * 1000; // 5 minutes

/**
 * localStorage keys
 */
const STORAGE_KEYS = {
  CURRENT_CONVERSATION_ID: 'current-conversation-id',
} as const;

/**
 * Store state interface
 */
interface ConversationState {
  // State
  conversations: Conversation[];
  currentId: string | null;
  loading: boolean;
  error: Error | null;

  // Cache metadata
  lastFetchedAt: number | null;

  // Computed
  isCacheValid: () => boolean;

  // Basic actions
  setConversations: (conversations: Conversation[]) => void;
  setCurrentId: (id: string | null) => void;
  setLoading: (loading: boolean) => void;
  setError: (error: Error | null) => void;

  // CRUD actions
  addConversation: (conversation: Conversation) => void;
  updateConversationLocal: (id: string, updates: Partial<Conversation>) => void;
  removeConversation: (id: string) => void;

  // Async actions
  loadConversations: (force?: boolean) => Promise<void>;
  togglePin: (id: string) => Promise<void>;
  editTitle: (id: string, newTitle: string) => Promise<void>;
  deleteConversation: (id: string) => Promise<void>;

  // Cache management
  invalidateCache: () => void;

  // Persistence
  loadCurrentIdFromStorage: () => void;
  saveCurrentIdToStorage: (id: string | null) => void;
}

/**
 * Conversation store using Zustand
 */
export const useConversationStore = create<ConversationState>((set, get) => ({
  // Initial state
  conversations: [],
  currentId: null,
  loading: false,
  error: null,
  lastFetchedAt: null,

  // Computed
  isCacheValid: () => {
    const { lastFetchedAt } = get();
    if (!lastFetchedAt) return false;
    return Date.now() - lastFetchedAt < CACHE_TTL_MS;
  },

  // Basic actions
  setConversations: (conversations) => {
    set({
      conversations,
      lastFetchedAt: Date.now(),
      error: null,
    });
  },

  setCurrentId: (id) => {
    set({ currentId: id });
    get().saveCurrentIdToStorage(id);
  },

  setLoading: (loading) => set({ loading }),

  setError: (error) => set({ error }),

  // CRUD actions
  addConversation: (conversation) => {
    set((state) => ({
      conversations: [conversation, ...state.conversations],
    }));
    get().invalidateCache();
  },

  updateConversationLocal: (id, updates) => {
    set((state) => ({
      conversations: state.conversations.map((c) =>
        c.id === id ? { ...c, ...updates } : c
      ),
    }));
  },

  removeConversation: (id) => {
    set((state) => ({
      conversations: state.conversations.filter((c) => c.id !== id),
      currentId: state.currentId === id ? null : state.currentId,
    }));
    get().invalidateCache();
  },

  // Async actions
  loadConversations: async (force = false) => {
    // Check cache unless force refresh
    if (!force && get().isCacheValid()) {
      if (import.meta.env.DEV) {
        console.log('[ConversationStore] Using cached conversations');
      }
      return;
    }

    try {
      set({ loading: true, error: null });

      const response = await fetchConversations(1, 50, 'recent', false);

      set({
        conversations: response.conversations,
        lastFetchedAt: Date.now(),
        loading: false,
      });

      if (import.meta.env.DEV) {
        console.log('[ConversationStore] Loaded conversations:', response.conversations.length);
      }
    } catch (err) {
      const error = err instanceof Error ? err : new Error('Failed to load conversations');
      set({ error, loading: false });

      if (import.meta.env.DEV) {
        console.error('[ConversationStore] Failed to load conversations:', error);
      }
    }
  },

  togglePin: async (id) => {
    const conversation = get().conversations.find((c) => c.id === id);
    if (!conversation) return;

    // Optimistic update
    const optimisticUpdate = { is_pinned: !conversation.is_pinned };
    get().updateConversationLocal(id, optimisticUpdate);

    try {
      const updated = await updateConversation(id, optimisticUpdate);

      // Update with server response
      get().updateConversationLocal(id, updated);

      if (import.meta.env.DEV) {
        console.log('[ConversationStore] Toggled pin:', id, updated.is_pinned);
      }
    } catch (err) {
      // Rollback on error
      get().updateConversationLocal(id, { is_pinned: conversation.is_pinned });

      const error = err instanceof Error ? err : new Error('Failed to toggle pin');
      set({ error });

      if (import.meta.env.DEV) {
        console.error('[ConversationStore] Failed to toggle pin:', error);
      }

      throw error;
    }
  },

  editTitle: async (id, newTitle) => {
    const conversation = get().conversations.find((c) => c.id === id);
    if (!conversation) return;

    // Optimistic update
    get().updateConversationLocal(id, { title: newTitle });

    try {
      const updated = await updateConversation(id, { title: newTitle });

      // Update with server response
      get().updateConversationLocal(id, updated);

      if (import.meta.env.DEV) {
        console.log('[ConversationStore] Updated title:', id, newTitle);
      }
    } catch (err) {
      // Rollback on error
      get().updateConversationLocal(id, { title: conversation.title });

      const error = err instanceof Error ? err : new Error('Failed to update title');
      set({ error });

      if (import.meta.env.DEV) {
        console.error('[ConversationStore] Failed to update title:', error);
      }

      throw error;
    }
  },

  deleteConversation: async (id) => {
    const conversation = get().conversations.find((c) => c.id === id);
    if (!conversation) return;

    // Optimistic update
    get().removeConversation(id);

    try {
      await apiDeleteConversation(id);

      if (import.meta.env.DEV) {
        console.log('[ConversationStore] Deleted conversation:', id);
      }
    } catch (err) {
      // Rollback on error
      set((state) => ({
        conversations: [...state.conversations, conversation].sort(
          (a, b) => new Date(b.last_message_at).getTime() - new Date(a.last_message_at).getTime()
        ),
      }));

      const error = err instanceof Error ? err : new Error('Failed to delete conversation');
      set({ error });

      if (import.meta.env.DEV) {
        console.error('[ConversationStore] Failed to delete conversation:', error);
      }

      throw error;
    }
  },

  // Cache management
  invalidateCache: () => {
    set({ lastFetchedAt: null });
  },

  // Persistence
  loadCurrentIdFromStorage: () => {
    try {
      const stored = localStorage.getItem(STORAGE_KEYS.CURRENT_CONVERSATION_ID);
      if (stored) {
        set({ currentId: stored });

        if (import.meta.env.DEV) {
          console.log('[ConversationStore] Loaded current ID from storage:', stored);
        }
      }
    } catch (err) {
      console.error('[ConversationStore] Failed to load current ID from storage:', err);
    }
  },

  saveCurrentIdToStorage: (id) => {
    try {
      if (id) {
        localStorage.setItem(STORAGE_KEYS.CURRENT_CONVERSATION_ID, id);
      } else {
        localStorage.removeItem(STORAGE_KEYS.CURRENT_CONVERSATION_ID);
      }

      if (import.meta.env.DEV) {
        console.log('[ConversationStore] Saved current ID to storage:', id);
      }
    } catch (err) {
      console.error('[ConversationStore] Failed to save current ID to storage:', err);
    }
  },
}));

/**
 * Initialize store on import
 */
// Load current ID from localStorage on mount
useConversationStore.getState().loadCurrentIdFromStorage();
