/**
 * Coordinator model selection persistence (Phase 3).
 * Follows the voiceSettings.ts pattern with localStorage.
 */

import { logger } from '../utils/logger';

const STORAGE_KEY = 'margot_selected_coordinator_model';
const EXPERIMENTAL_TOGGLE_KEY = 'margot_show_experimental_models';

/**
 * Load the persisted coordinator model selection.
 * Returns null if no selection (use backend default).
 */
export function loadSelectedModel(): string | null {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored) {
      logger.info('[ModelSettings] Loaded selected model:', stored);
      return stored;
    }
  } catch (error) {
    logger.error('[ModelSettings] Failed to load selected model:', error);
  }
  return null;
}

/**
 * Save the coordinator model selection.
 * Pass null to reset to backend default.
 */
export function saveSelectedModel(modelId: string | null): void {
  try {
    if (modelId === null) {
      localStorage.removeItem(STORAGE_KEY);
      logger.info('[ModelSettings] Model selection reset to default');
    } else {
      localStorage.setItem(STORAGE_KEY, modelId);
      logger.info('[ModelSettings] Saved selected model:', modelId);
    }
  } catch (error) {
    logger.error('[ModelSettings] Failed to save selected model:', error);
  }
}

/**
 * Load the "show experimental models" toggle state.
 */
export function loadShowExperimental(): boolean {
  try {
    return localStorage.getItem(EXPERIMENTAL_TOGGLE_KEY) === 'true';
  } catch {
    return false;
  }
}

/**
 * Save the "show experimental models" toggle state.
 */
export function saveShowExperimental(show: boolean): void {
  try {
    localStorage.setItem(EXPERIMENTAL_TOGGLE_KEY, String(show));
  } catch (error) {
    logger.error('[ModelSettings] Failed to save experimental toggle:', error);
  }
}
