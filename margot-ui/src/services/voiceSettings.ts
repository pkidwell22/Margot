/**
 * Voice settings management with localStorage persistence
 */

export interface VoiceSettings {
  ttsEnabled: boolean;
  voiceId: string;
  speed: number; // 0.5 - 2.0
  autoPlay: boolean;
  sttEnabled: boolean;
  autoSendOnVoice: boolean;
}

export const DEFAULT_VOICE_SETTINGS: VoiceSettings = {
  ttsEnabled: false,
  voiceId: import.meta.env.VITE_ELEVENLABS_VOICE_ID || '',
  speed: 1.0,
  autoPlay: true,
  sttEnabled: false,
  autoSendOnVoice: false,
};

const STORAGE_KEY = 'margot_voice_settings';

/**
 * Save voice settings to localStorage
 */
export const saveVoiceSettings = (settings: VoiceSettings): void => {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
    logger.info('[Settings] Voice settings saved:', settings);
  } catch (error) {
    logger.error('[Settings] Failed to save voice settings:', error);
  }
};

/**
 * Load voice settings from localStorage
 */
export const loadVoiceSettings = (): VoiceSettings => {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);

    if (stored) {
      const parsed = JSON.parse(stored) as VoiceSettings;
      logger.info('[Settings] Voice settings loaded:', parsed);
      return parsed;
    }
  } catch (error) {
    logger.error('[Settings] Failed to load voice settings:', error);
  }

  logger.info('[Settings] Using default voice settings');
  return DEFAULT_VOICE_SETTINGS;
};

/**
 * Update a specific voice setting
 */
export const updateVoiceSetting = <K extends keyof VoiceSettings>(
  key: K,
  value: VoiceSettings[K]
): VoiceSettings => {
  const current = loadVoiceSettings();
  const updated = { ...current, [key]: value };
  saveVoiceSettings(updated);
  return updated;
};

/**
 * Reset voice settings to defaults
 */
export const resetVoiceSettings = (): void => {
  saveVoiceSettings(DEFAULT_VOICE_SETTINGS);
  logger.info('[Settings] Voice settings reset to defaults');
};
import { logger } from '../utils/logger';
