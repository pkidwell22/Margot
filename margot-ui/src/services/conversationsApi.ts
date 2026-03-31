import { ConversationListResponse, Conversation } from '../types';
import { getUserId } from '../utils/userManager';
import { API_URL } from '../config/api';

const API_BASE_URL = API_URL;

export type PaginationMode = 'cursor' | 'offset';

export interface ConversationFetchOptions {
  cursor?: string | null;
  paginationMode?: PaginationMode;
}

export interface ConversationMessageRecord {
  role: string;
  content: string;
  timestamp: string;
  metadata?: any;
}

export interface ConversationMessagesResponse {
  conversation_id: string;
  messages: ConversationMessageRecord[];
  has_more: boolean;
  next_cursor: string | null;
  total_count: number;
}

type HttpError = Error & { status?: number };

export interface ReorderPinnedConversationsResponse {
  ordered_ids: string[];
  updated_count: number;
}

export interface BulkDeleteConversationsResponse {
  deleted_ids: string[];
  deleted_count: number;
}

async function getErrorDetail(response: Response): Promise<string> {
  let detail = response.statusText;

  try {
    const payload = await response.json();
    if (payload?.detail && typeof payload.detail === 'string') {
      detail = payload.detail;
    }
  } catch {
    // Ignore JSON parse errors and fallback to status text.
  }

  return detail;
}

function getFilenameFromContentDisposition(
  contentDisposition: string | null,
  fallbackFilename: string
): string {
  if (!contentDisposition) {
    return fallbackFilename;
  }

  const filenameMatch = contentDisposition.match(/filename="?([^";]+)"?/i);
  return filenameMatch?.[1] ?? fallbackFilename;
}

async function downloadAttachment(
  response: Response,
  fallbackFilename: string
): Promise<void> {
  const filename = getFilenameFromContentDisposition(
    response.headers.get('Content-Disposition'),
    fallbackFilename
  );

  const blob = await response.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  window.URL.revokeObjectURL(url);
  document.body.removeChild(a);
}

/**
 * Fetch conversations for the current user
 */
export async function fetchConversations(
  page: number = 1,
  limit: number = 100,
  sort: 'recent' | 'created' | 'pinned' = 'recent',
  pinnedOnly: boolean = false,
  options: ConversationFetchOptions = {}
): Promise<ConversationListResponse> {
  const userId = getUserId();
  const { cursor = null, paginationMode = 'cursor' } = options;

  const params = new URLSearchParams({
    user_id: userId,
    limit: limit.toString(),
    sort,
    pinned_only: pinnedOnly.toString(),
  });

  if (paginationMode === 'cursor' && cursor) {
    params.set('cursor', cursor);
  } else {
    params.set('page', page.toString());
  }

  const response = await fetch(`${API_BASE_URL}/conversations?${params}`, {
    method: 'GET',
    headers: {
      'Content-Type': 'application/json',
    },
  });

  if (!response.ok) {
    let detail = response.statusText;

    try {
      const payload = await response.json();
      if (payload?.detail && typeof payload.detail === 'string') {
        detail = payload.detail;
      }
    } catch {
      // Ignore JSON parse errors and fallback to status text.
    }

    const error = new Error(
      `Failed to fetch conversations (${response.status}): ${detail}`
    ) as HttpError;
    error.status = response.status;
    throw error;
  }

  return response.json();
}

/**
 * Update conversation (pin/unpin, edit title)
 */
export async function updateConversation(
  conversationId: string,
  updates: { title?: string; is_pinned?: boolean }
): Promise<Conversation> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/conversations/${conversationId}?${params}`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(updates),
  });

  if (!response.ok) {
    throw new Error(`Failed to update conversation: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Reorder pinned conversations by explicit ID order.
 */
export async function reorderPinnedConversations(
  orderedIds: string[]
): Promise<ReorderPinnedConversationsResponse> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/conversations/reorder-pins?${params}`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ ordered_ids: orderedIds }),
  });

  if (!response.ok) {
    throw new Error(`Failed to reorder pinned conversations: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Delete conversation
 */
export async function deleteConversation(conversationId: string): Promise<void> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/conversations/${conversationId}?${params}`, {
    method: 'DELETE',
  });

  if (!response.ok) {
    throw new Error(`Failed to delete conversation: ${response.statusText}`);
  }
}

/**
 * Bulk delete conversations.
 */
export async function bulkDeleteConversations(
  ids: string[]
): Promise<BulkDeleteConversationsResponse> {
  if (ids.length === 0) {
    return {
      deleted_ids: [],
      deleted_count: 0,
    };
  }

  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/conversations/bulk?${params}`, {
    method: 'DELETE',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ ids }),
  });

  if (!response.ok) {
    const detail = await getErrorDetail(response);
    throw new Error(`Failed to bulk delete conversations (${response.status}): ${detail}`);
  }

  return response.json();
}

/**
 * Generate title for conversation
 */
export async function generateTitle(conversationId: string): Promise<{ title: string }> {
  const response = await fetch(`${API_BASE_URL}/conversations/${conversationId}/generate-title`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
  });

  if (!response.ok) {
    throw new Error(`Failed to generate title: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Search conversations by query
 */
export async function searchConversations(
  query: string,
  limit: number = 20
): Promise<Conversation[]> {
  const userId = getUserId();
  const params = new URLSearchParams({
    user_id: userId,
    q: query,
    limit: limit.toString(),
  });

  const response = await fetch(`${API_BASE_URL}/conversations/search?${params}`, {
    method: 'GET',
    headers: {
      'Content-Type': 'application/json',
    },
  });

  if (!response.ok) {
    throw new Error(`Failed to search conversations: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Fetch messages for a conversation
 */
export async function fetchConversationMessages(
  conversationId: string,
  options: { limit?: number; before?: string | null } = {}
): Promise<ConversationMessagesResponse> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });
  if (options.limit) {
    params.set('limit', String(options.limit));
  }
  if (options.before) {
    params.set('before', options.before);
  }

  const response = await fetch(`${API_BASE_URL}/conversations/${conversationId}/messages?${params}`, {
    method: 'GET',
    headers: {
      'Content-Type': 'application/json',
    },
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch conversation messages: ${response.statusText}`);
  }

  return response.json();
}

/**
 * Export conversation (downloads file)
 */
export async function exportConversation(
  conversationId: string,
  format: 'json' | 'markdown' = 'json'
): Promise<void> {
  const userId = getUserId();
  const params = new URLSearchParams({
    user_id: userId,
    format,
  });

  const response = await fetch(`${API_BASE_URL}/conversations/${conversationId}/export?${params}`, {
    method: 'GET',
  });

  if (!response.ok) {
    const detail = await getErrorDetail(response);
    throw new Error(`Failed to export conversation (${response.status}): ${detail}`);
  }

  await downloadAttachment(
    response,
    `conversation-${conversationId}.${format === 'json' ? 'json' : 'md'}`
  );
}

/**
 * Bulk export conversations as zip archive.
 */
export async function bulkExportConversations(
  ids: string[],
  format: 'json' | 'markdown' = 'json'
): Promise<void> {
  if (ids.length === 0) {
    return;
  }

  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/conversations/bulk-export?${params}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ ids, format }),
  });

  if (!response.ok) {
    const detail = await getErrorDetail(response);
    throw new Error(`Failed to bulk export conversations (${response.status}): ${detail}`);
  }

  await downloadAttachment(response, `conversations-export-${ids.length}.zip`);
}
