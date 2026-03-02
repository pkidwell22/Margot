/**
 * User ID management utilities
 * Handles persistent user identification for memory system
 */

const USER_ID_KEY = 'margot_user_id';

/**
 * Generate a simple UUID v4
 */
function generateUUID(): string {
  // Prefer crypto.randomUUID when available (modern browsers)
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
    const r = Math.random() * 16 | 0;
    const v = c === 'x' ? r : (r & 0x3 | 0x8);
    return v.toString(16);
  });
}

/**
 * Get or create a persistent user ID
 * Generated once on first launch, then persisted in localStorage
 */
export function getUserId(): string {
  try {
    let userId = localStorage.getItem(USER_ID_KEY);

    if (!userId) {
      userId = generateUUID();
      localStorage.setItem(USER_ID_KEY, userId);
      console.log('[UserManager] Generated new user ID:', userId);
    }

    return userId;
  } catch (error) {
    // Fallback if localStorage is not available
    console.error('[UserManager] localStorage not available:', error);
    return generateUUID();
  }
}

/**
 * Generate a new conversation ID
 */
export function generateConversationId(): string {
  return 'conv_' + Date.now() + '_' + generateUUID().substring(0, 8);
}

/**
 * Clear user ID (for testing/debugging)
 */
export function clearUserId(): void {
  try {
    localStorage.removeItem(USER_ID_KEY);
    console.log('[UserManager] User ID cleared');
  } catch (error) {
    console.error('[UserManager] Failed to clear user ID:', error);
  }
}
