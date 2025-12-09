/**
 * User ID management utilities
 * Handles persistent user identification for memory system
 */

const USER_ID_KEY = 'margot_user_id';

/**
 * Generate a simple UUID v4
 */
function generateUUID(): string {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
    const r = Math.random() * 16 | 0;
    const v = c === 'x' ? r : (r & 0x3 | 0x8);
    return v.toString(16);
  });
}

/**
 * Get or create a persistent user ID
 * Stored in localStorage for persistence across sessions
 */
export function getUserId(): string {
  try {
    // Check if user ID exists in localStorage
    let userId = localStorage.getItem(USER_ID_KEY);

    if (!userId) {
      // Generate new user ID
      userId = generateUUID();
      localStorage.setItem(USER_ID_KEY, userId);
      console.log('[UserManager] Created new user ID:', userId);
    }
    // Note: Removed the "Using existing user ID" log to prevent log spam on re-renders

    return userId;
  } catch (error) {
    // Fallback if localStorage is not available
    console.error('[UserManager] localStorage not available:', error);
    return 'anonymous-' + generateUUID();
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
