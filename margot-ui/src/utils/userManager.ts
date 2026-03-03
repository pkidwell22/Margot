/**
 * User ID management utilities
 * Handles persistent user identification for memory system
 */

import { logger } from './logger';

const USER_ID_KEY = 'margot_user_id';
const CANONICAL_USER_ID = 'c1d707fd-3cee-4ad4-a20d-3ba4eda2258e';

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

    if (!userId || userId !== CANONICAL_USER_ID) {
      userId = CANONICAL_USER_ID;
      localStorage.setItem(USER_ID_KEY, userId);
      logger.info('[UserManager] Locked canonical user ID:', userId);
    }

    return userId;
  } catch (error) {
    // Fallback if localStorage is not available
    logger.error('[UserManager] localStorage not available:', error);
    return CANONICAL_USER_ID;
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
    logger.info('[UserManager] User ID cleared');
  } catch (error) {
    logger.error('[UserManager] Failed to clear user ID:', error);
  }
}
