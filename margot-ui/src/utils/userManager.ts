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

// Primary user ID - matches existing memories in database
const PRIMARY_USER_ID = 'c1d707fd-3cee-4ad4-a20d-3ba4eda2258e';

/**
 * Get or create a persistent user ID
 * Stored in localStorage for persistence across sessions
 */
export function getUserId(): string {
  try {
    // Check if user ID exists in localStorage
    let userId = localStorage.getItem(USER_ID_KEY);

    if (!userId || userId !== PRIMARY_USER_ID) {
      // Use the primary user ID to access existing memories
      userId = PRIMARY_USER_ID;
      localStorage.setItem(USER_ID_KEY, userId);
      console.log('[UserManager] Set primary user ID:', userId);
    }

    return userId;
  } catch (error) {
    // Fallback if localStorage is not available
    console.error('[UserManager] localStorage not available:', error);
    return PRIMARY_USER_ID;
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
