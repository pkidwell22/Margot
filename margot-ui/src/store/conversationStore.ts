import { create } from 'zustand';
import { Conversation } from '../types';
import {
  fetchConversations,
  type PaginationMode,
  reorderPinnedConversations as apiReorderPinnedConversations,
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
  ACCORDION_STATE: 'conversation-accordion-state',
} as const;

type HttpError = Error & { status?: number };

function hasHttpStatus(error: unknown, status: number): error is HttpError {
  return error instanceof Error && (error as HttpError).status === status;
}

function mergeUniqueConversations(
  existing: Conversation[],
  incoming: Conversation[]
): Conversation[] {
  if (incoming.length === 0) {
    return existing;
  }

  const seen = new Set(existing.map((conversation) => conversation.id));
  const dedupedIncoming = incoming.filter((conversation) => {
    if (seen.has(conversation.id)) {
      return false;
    }
    seen.add(conversation.id);
    return true;
  });

  if (dedupedIncoming.length === 0) {
    return existing;
  }

  return [...existing, ...dedupedIncoming];
}

/**
 * Store state interface
 */
interface ConversationState {
  // State
  conversations: Conversation[];
  currentId: string | null;
  isSelectMode: boolean;
  selectedConversationIds: string[];
  lastSelectedConversationId: string | null;
  loading: boolean;
  error: Error | null;

  // Cache metadata
  lastFetchedAt: number | null;

  // Pagination metadata (cursor migration groundwork)
  hasMore: boolean;
  nextCursor: string | null;
  paginationMode: PaginationMode;
  currentPage: number;
  isLoadingMore: boolean;

  // Accordion UI state (persisted)
  accordionState: Record<string, boolean>;

  // Computed
  isCacheValid: () => boolean;

  // Basic actions
  setConversations: (conversations: Conversation[]) => void;
  setCurrentId: (id: string | null) => void;
  setLoading: (loading: boolean) => void;
  setError: (error: Error | null) => void;
  toggleAccordionSection: (key: string) => void;
  setSelectMode: (enabled: boolean) => void;
  toggleSelectMode: () => void;
  clearSelection: () => void;
  toggleConversationSelection: (
    id: string,
    orderedIds: string[],
    options?: { shiftKey?: boolean }
  ) => void;
  toggleGroupSelection: (ids: string[]) => void;

  // CRUD actions
  addConversation: (conversation: Conversation) => void;
  updateConversationLocal: (id: string, updates: Partial<Conversation>) => void;
  removeConversation: (id: string) => void;

  // Async actions
  loadConversations: (force?: boolean) => Promise<void>;
  loadMoreConversations: () => Promise<void>;
  togglePin: (id: string) => Promise<void>;
  reorderPinnedConversations: (orderedIds: string[]) => Promise<void>;
  editTitle: (id: string, newTitle: string) => Promise<void>;
  deleteConversation: (id: string) => Promise<void>;

  // Cache management
  invalidateCache: () => void;

  // Persistence
  loadCurrentIdFromStorage: () => void;
  saveCurrentIdToStorage: (id: string | null) => void;
  loadAccordionStateFromStorage: () => void;
  saveAccordionStateToStorage: (accordionState: Record<string, boolean>) => void;
}

/**
 * Conversation store using Zustand
 */
export const useConversationStore = create<ConversationState>((set, get) => ({
  // Initial state
  conversations: [],
  currentId: null,
  isSelectMode: false,
  selectedConversationIds: [],
  lastSelectedConversationId: null,
  loading: false,
  error: null,
  lastFetchedAt: null,
  hasMore: false,
  nextCursor: null,
  paginationMode: 'cursor',
  currentPage: 1,
  isLoadingMore: false,
  accordionState: {},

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

  setSelectMode: (enabled) => {
    if (!enabled) {
      set({
        isSelectMode: false,
        selectedConversationIds: [],
        lastSelectedConversationId: null,
      });
      return;
    }

    set({ isSelectMode: true });
  },

  toggleSelectMode: () => {
    const { isSelectMode } = get();
    get().setSelectMode(!isSelectMode);
  },

  clearSelection: () => {
    set({
      selectedConversationIds: [],
      lastSelectedConversationId: null,
    });
  },

  toggleConversationSelection: (id, orderedIds, options) => {
    set((state) => {
      const shiftKey = options?.shiftKey ?? false;
      const selectedIds = new Set(state.selectedConversationIds);

      if (shiftKey && state.lastSelectedConversationId) {
        const currentIndex = orderedIds.indexOf(id);
        const anchorIndex = orderedIds.indexOf(state.lastSelectedConversationId);

        if (currentIndex >= 0 && anchorIndex >= 0) {
          const start = Math.min(anchorIndex, currentIndex);
          const end = Math.max(anchorIndex, currentIndex);

          for (let index = start; index <= end; index += 1) {
            selectedIds.add(orderedIds[index]);
          }

          return {
            selectedConversationIds: Array.from(selectedIds),
            lastSelectedConversationId: id,
          };
        }
      }

      if (selectedIds.has(id)) {
        selectedIds.delete(id);
      } else {
        selectedIds.add(id);
      }

      return {
        selectedConversationIds: Array.from(selectedIds),
        lastSelectedConversationId: id,
      };
    });
  },

  toggleGroupSelection: (ids) => {
    if (ids.length === 0) {
      return;
    }

    set((state) => {
      const normalizedIds = Array.from(new Set(ids));
      const selectedIds = new Set(state.selectedConversationIds);
      const areAllSelected = normalizedIds.every((id) => selectedIds.has(id));

      if (areAllSelected) {
        normalizedIds.forEach((id) => selectedIds.delete(id));
      } else {
        normalizedIds.forEach((id) => selectedIds.add(id));
      }

      const nextLastSelectedConversationId = areAllSelected
        ? normalizedIds.includes(state.lastSelectedConversationId ?? '')
          ? null
          : state.lastSelectedConversationId
        : normalizedIds[normalizedIds.length - 1];

      return {
        selectedConversationIds: Array.from(selectedIds),
        lastSelectedConversationId: nextLastSelectedConversationId,
      };
    });
  },

  toggleAccordionSection: (key) => {
    const previousState = get().accordionState;
    const nextAccordionState = {
      ...previousState,
      [key]: !(previousState[key] ?? false),
    };

    set({ accordionState: nextAccordionState });
    get().saveAccordionStateToStorage(nextAccordionState);
  },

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
      selectedConversationIds: state.selectedConversationIds.filter(
        (selectedId) => selectedId !== id
      ),
      lastSelectedConversationId:
        state.lastSelectedConversationId === id
          ? null
          : state.lastSelectedConversationId,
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

      const response = await fetchConversations(1, 100, 'recent', false, {
        paginationMode: 'cursor',
        cursor: null,
      });

      const resolvedPaginationMode: PaginationMode =
        response.has_more && !response.next_cursor ? 'offset' : 'cursor';

      const availableConversationIds = new Set(
        response.conversations.map((conversation) => conversation.id)
      );
      const selectedConversationIds = get().selectedConversationIds.filter((id) =>
        availableConversationIds.has(id)
      );
      const currentLastSelectedConversationId = get().lastSelectedConversationId;
      const lastSelectedConversationId =
        currentLastSelectedConversationId &&
        availableConversationIds.has(currentLastSelectedConversationId)
          ? currentLastSelectedConversationId
          : null;

      set({
        conversations: response.conversations,
        lastFetchedAt: Date.now(),
        loading: false,
        hasMore: response.has_more,
        nextCursor: response.next_cursor ?? null,
        paginationMode: resolvedPaginationMode,
        currentPage: 1,
        isLoadingMore: false,
        selectedConversationIds,
        lastSelectedConversationId,
      });

      if (import.meta.env.DEV) {
        console.log('[ConversationStore] Loaded conversations:', response.conversations.length);
      }
    } catch (err) {
      const error = err instanceof Error ? err : new Error('Failed to load conversations');
      set({ error, loading: false, isLoadingMore: false });

      if (import.meta.env.DEV) {
        console.error('[ConversationStore] Failed to load conversations:', error);
      }
    }
  },

  loadMoreConversations: async () => {
    const state = get();
    if (!state.hasMore || state.loading || state.isLoadingMore) {
      return;
    }

    const loadMoreOffset = async () => {
      const currentState = get();
      const nextPage = currentState.currentPage + 1;
      const response = await fetchConversations(nextPage, 100, 'recent', false, {
        paginationMode: 'offset',
        cursor: null,
      });

      set((nextState) => ({
        conversations: mergeUniqueConversations(nextState.conversations, response.conversations),
        hasMore: response.has_more,
        nextCursor: response.next_cursor ?? null,
        paginationMode: 'offset',
        currentPage: nextPage,
        isLoadingMore: false,
      }));
    };

    try {
      set({ isLoadingMore: true, error: null });

      const {
        paginationMode,
        nextCursor,
        currentPage,
      } = get();

      if (paginationMode === 'cursor') {
        if (!nextCursor) {
          if (import.meta.env.DEV) {
            console.warn('[ConversationStore] Missing cursor while hasMore=true, falling back to offset pagination');
          }
          set({ paginationMode: 'offset' });
          await loadMoreOffset();
          return;
        }

        try {
          const response = await fetchConversations(currentPage + 1, 100, 'recent', false, {
            paginationMode: 'cursor',
            cursor: nextCursor,
          });

          const resolvedPaginationMode: PaginationMode =
            response.has_more && !response.next_cursor ? 'offset' : 'cursor';

          set((nextState) => ({
            conversations: mergeUniqueConversations(nextState.conversations, response.conversations),
            hasMore: response.has_more,
            nextCursor: response.next_cursor ?? null,
            paginationMode: resolvedPaginationMode,
            currentPage: nextState.currentPage + 1,
            isLoadingMore: false,
          }));

          return;
        } catch (err) {
          if (!hasHttpStatus(err, 400)) {
            throw err;
          }

          if (import.meta.env.DEV) {
            console.warn('[ConversationStore] Cursor pagination request was rejected, retrying with offset pagination');
          }

          set({ paginationMode: 'offset', nextCursor: null });
          await loadMoreOffset();
          return;
        }
      }

      await loadMoreOffset();
    } catch (err) {
      const error = err instanceof Error ? err : new Error('Failed to load more conversations');
      set({ error, isLoadingMore: false });

      if (import.meta.env.DEV) {
        console.error('[ConversationStore] Failed to load more conversations:', error);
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
      get().invalidateCache();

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

  reorderPinnedConversations: async (orderedIds) => {
    if (orderedIds.length === 0) {
      return;
    }

    const previousConversations = get().conversations;
    const requestedOrderById = new Map(orderedIds.map((conversationId, index) => [conversationId, index]));

    // Optimistic update: immediately reflect requested pin order.
    set((state) => ({
      conversations: state.conversations.map((conversation) => {
        const requestedOrder = requestedOrderById.get(conversation.id);
        if (requestedOrder === undefined) {
          return conversation;
        }

        return {
          ...conversation,
          is_pinned: true,
          pin_order: requestedOrder,
        };
      }),
    }));

    try {
      const result = await apiReorderPinnedConversations(orderedIds);
      const serverOrderById = new Map(result.ordered_ids.map((conversationId, index) => [conversationId, index]));

      set((state) => ({
        conversations: state.conversations.map((conversation) => {
          const serverOrder = serverOrderById.get(conversation.id);
          if (serverOrder === undefined) {
            return conversation;
          }

          return {
            ...conversation,
            is_pinned: true,
            pin_order: serverOrder,
          };
        }),
      }));

      get().invalidateCache();

      if (import.meta.env.DEV) {
        console.log('[ConversationStore] Reordered pinned conversations:', result.ordered_ids);
      }
    } catch (err) {
      set({
        conversations: previousConversations,
      });

      const error = err instanceof Error ? err : new Error('Failed to reorder pinned conversations');
      set({ error });

      if (import.meta.env.DEV) {
        console.error('[ConversationStore] Failed to reorder pinned conversations:', error);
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
      get().invalidateCache();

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

  loadAccordionStateFromStorage: () => {
    try {
      const stored = localStorage.getItem(STORAGE_KEYS.ACCORDION_STATE);
      if (!stored) {
        return;
      }

      const parsed = JSON.parse(stored);
      if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
        return;
      }

      const normalized: Record<string, boolean> = {};
      for (const [key, value] of Object.entries(parsed)) {
        if (typeof value === 'boolean') {
          normalized[key] = value;
        }
      }

      set({ accordionState: normalized });

      if (import.meta.env.DEV) {
        console.log('[ConversationStore] Loaded accordion state from storage:', normalized);
      }
    } catch (err) {
      console.error('[ConversationStore] Failed to load accordion state from storage:', err);
    }
  },

  saveAccordionStateToStorage: (accordionState) => {
    try {
      localStorage.setItem(STORAGE_KEYS.ACCORDION_STATE, JSON.stringify(accordionState));

      if (import.meta.env.DEV) {
        console.log('[ConversationStore] Saved accordion state to storage:', accordionState);
      }
    } catch (err) {
      console.error('[ConversationStore] Failed to save accordion state to storage:', err);
    }
  },
}));

/**
 * Initialize store on import
 */
// Load current ID from localStorage on mount
useConversationStore.getState().loadCurrentIdFromStorage();
useConversationStore.getState().loadAccordionStateFromStorage();
