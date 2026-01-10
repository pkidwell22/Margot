import { ConversationListResponse, Conversation } from '../types';
import { getUserId } from '../utils/userManager';

const API_BASE_URL = 'http://127.0.0.1:8000/api';

/**
 * Fetch conversations for the current user
 */
export async function fetchConversations(
  page: number = 1,
  limit: number = 50,
  sort: 'recent' | 'created' | 'pinned' = 'recent',
  pinnedOnly: boolean = false
): Promise<ConversationListResponse> {
  const userId = getUserId();
  const params = new URLSearchParams({
    user_id: userId,
    page: page.toString(),
    limit: limit.toString(),
    sort,
    pinned_only: pinnedOnly.toString(),
  });

  const response = await fetch(`${API_BASE_URL}/conversations?${params}`, {
    method: 'GET',
    headers: {
      'Content-Type': 'application/json',
    },
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch conversations: ${response.statusText}`);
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
  conversationId: string
): Promise<{ conversation_id: string; messages: Array<{ role: string; content: string; timestamp: string; metadata?: any }> }> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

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
    throw new Error(`Failed to export conversation: ${response.statusText}`);
  }

  // Get filename from Content-Disposition header or use default
  const contentDisposition = response.headers.get('Content-Disposition');
  let filename = `conversation-${conversationId}.${format === 'json' ? 'json' : 'md'}`;

  if (contentDisposition) {
    const filenameMatch = contentDisposition.match(/filename="?(.+)"?/);
    if (filenameMatch) {
      filename = filenameMatch[1];
    }
  }

  // Download file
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
