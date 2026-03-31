import { useCallback, useEffect, useState } from 'react';
import { logger } from '../utils/logger';

const STORAGE_KEY = 'margot-conversation-ui:v1';
const NEW_CONVERSATION_KEY = '__new__';
const WRITE_DEBOUNCE_MS = 250;
const MAX_ENTRIES = 100;
const TRIM_TO_ENTRIES = 50;
const MAX_DRAFT_LENGTH = 5000;

type ConversationUIEntry = {
  draft: string;
  expandedTraceItems: Record<string, boolean>;
  timestamp: number;
};

type ConversationUIState = Record<string, ConversationUIEntry>;

function toStorageKey(conversationId: string | null): string {
  return conversationId || NEW_CONVERSATION_KEY;
}

function readState(): ConversationUIState {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return {};
    }

    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return {};
    }

    const normalized: ConversationUIState = {};
    for (const [key, value] of Object.entries(parsed)) {
      if (!value || typeof value !== 'object' || Array.isArray(value)) {
        continue;
      }

      const entry = value as Partial<ConversationUIEntry>;

      const draft = typeof entry.draft === 'string' ? entry.draft.slice(0, MAX_DRAFT_LENGTH) : '';
      const timestamp = typeof entry.timestamp === 'number' ? entry.timestamp : Date.now();
      const expandedTraceItems =
        entry.expandedTraceItems && typeof entry.expandedTraceItems === 'object' && !Array.isArray(entry.expandedTraceItems)
          ? Object.fromEntries(
              Object.entries(entry.expandedTraceItems).filter((item): item is [string, boolean] => typeof item[0] === 'string' && typeof item[1] === 'boolean')
            )
          : {};
      normalized[key] = { draft, expandedTraceItems, timestamp };
    }

    return normalized;
  } catch (error) {
    logger.warn('[ConversationUIState] Failed to read state from localStorage:', error);
    return {};
  }
}

function writeState(state: ConversationUIState): void {
  try {
    let nextState = state;
    const entries = Object.entries(nextState);
    if (entries.length > MAX_ENTRIES) {
      const trimmed = entries
        .sort((left, right) => right[1].timestamp - left[1].timestamp)
        .slice(0, TRIM_TO_ENTRIES);
      nextState = Object.fromEntries(trimmed);
    }

    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(nextState));
  } catch (error) {
    logger.warn('[ConversationUIState] Failed to write state to localStorage:', error);
  }
}

function updateConversationEntry(
  conversationId: string | null,
  updater: (entry: ConversationUIEntry | null) => ConversationUIEntry | null,
): void {
  const storageKey = toStorageKey(conversationId);
  const state = readState();
  const nextEntry = updater(state[storageKey] || null);

  if (!nextEntry || (!nextEntry.draft && Object.keys(nextEntry.expandedTraceItems).length === 0)) {
    delete state[storageKey];
  } else {
    state[storageKey] = nextEntry;
  }

  writeState(state);
}

function persistDraft(conversationId: string | null, draft: string): void {
  const trimmedDraft = draft.slice(0, MAX_DRAFT_LENGTH);
  updateConversationEntry(conversationId, (entry) => ({
    draft: trimmedDraft,
    expandedTraceItems: entry?.expandedTraceItems || {},
    timestamp: Date.now(),
  }));
}

function loadDraft(conversationId: string | null): string {
  const entry = readState()[toStorageKey(conversationId)];
  return entry?.draft || '';
}

function loadExpandedTraceItems(conversationId: string | null): Record<string, boolean> {
  const entry = readState()[toStorageKey(conversationId)];
  return entry?.expandedTraceItems || {};
}

export function clearConversationUIState(conversationId: string | null): void {
  persistDraft(conversationId, '');
}

export function useConversationUIState(conversationId: string | null) {
  const [draft, setDraftState] = useState<string>(() => loadDraft(conversationId));
  const [expandedTraceItems, setExpandedTraceItems] = useState<Record<string, boolean>>(() => loadExpandedTraceItems(conversationId));

  useEffect(() => {
    setDraftState(loadDraft(conversationId));
    setExpandedTraceItems(loadExpandedTraceItems(conversationId));
  }, [conversationId]);

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      persistDraft(conversationId, draft);
    }, WRITE_DEBOUNCE_MS);

    return () => {
      window.clearTimeout(timeoutId);
      persistDraft(conversationId, draft);
    };
  }, [conversationId, draft]);

  const setDraft = useCallback((value: string | ((current: string) => string)) => {
    setDraftState((current) => {
      const nextDraft = typeof value === 'function' ? value(current) : value;
      return nextDraft.slice(0, MAX_DRAFT_LENGTH);
    });
  }, []);

  const clearDraft = useCallback(() => {
    setDraftState('');
    persistDraft(conversationId, '');
  }, [conversationId]);

  const setTraceItemExpanded = useCallback((itemId: string, expanded: boolean) => {
    setExpandedTraceItems((current) => {
      const next = { ...current };
      if (expanded) {
        next[itemId] = true;
      } else {
        delete next[itemId];
      }

      updateConversationEntry(conversationId, (entry) => ({
        draft: entry?.draft || '',
        expandedTraceItems: next,
        timestamp: Date.now(),
      }));

      return next;
    });
  }, [conversationId]);

  const isTraceItemExpanded = useCallback((itemId: string) => Boolean(expandedTraceItems[itemId]), [expandedTraceItems]);

  return {
    draft,
    setDraft,
    clearDraft,
    isTraceItemExpanded,
    setTraceItemExpanded,
  };
}
