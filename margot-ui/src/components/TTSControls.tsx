/**
 * TTS control buttons for enabling/disabling text-to-speech
 */
import { useState, useEffect } from 'react';
import { loadVoiceSettings, saveVoiceSettings } from '../services/voiceSettings';

interface TTSControlsProps {
  enabled: boolean;
  onToggle: (enabled: boolean) => void;
  isPlaying: boolean;
  onStop: () => void;
}

export const TTSControls = ({
  enabled,
  onToggle,
  isPlaying,
  onStop,
}: TTSControlsProps) => {
  const [speed, setSpeed] = useState(1.0);

  // Load speed from settings
  useEffect(() => {
    const settings = loadVoiceSettings();
    setSpeed(settings.speed);
  }, []);

  const handleToggle = () => {
    onToggle(!enabled);
  };

  const handleSpeedChange = (newSpeed: number) => {
    setSpeed(newSpeed);
    const settings = loadVoiceSettings();
    saveVoiceSettings({ ...settings, speed: newSpeed });
  };

  return (
    <div className="tts-controls">
      {/* TTS Enable/Disable Toggle */}
      <button
        type="button"
        onClick={handleToggle}
        className={`tts-toggle-button ${enabled ? 'enabled' : 'disabled'}`}
        title={enabled ? 'Disable voice responses' : 'Enable voice responses'}
      >
        {enabled ? (
          <svg
            className="tts-icon"
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          >
            {/* Speaker with sound waves */}
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
            <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
            <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
          </svg>
        ) : (
          <svg
            className="tts-icon"
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          >
            {/* Speaker muted */}
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
            <line x1="23" y1="9" x2="17" y2="15" />
            <line x1="17" y1="9" x2="23" y2="15" />
          </svg>
        )}
        <span className="tts-label">
          {enabled ? 'Voice On' : 'Voice Off'}
        </span>
      </button>

      {/* Stop Button (visible when playing) */}
      {isPlaying && (
        <button
          type="button"
          onClick={onStop}
          className="tts-stop-button pulse"
          title="Stop audio"
        >
          <svg
            className="tts-icon"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="currentColor"
          >
            <rect x="6" y="6" width="12" height="12" />
          </svg>
        </button>
      )}

      {/* Speed Control (shown when TTS enabled) */}
      {enabled && (
        <div className="tts-speed-control">
          <label htmlFor="tts-speed" className="tts-speed-label">
            Speed:
          </label>
          <input
            id="tts-speed"
            type="range"
            min="0.5"
            max="2.0"
            step="0.1"
            value={speed}
            onChange={(e) => handleSpeedChange(parseFloat(e.target.value))}
            className="tts-speed-slider"
            title={`Playback speed: ${speed.toFixed(1)}x`}
          />
          <span className="tts-speed-value">{speed.toFixed(1)}x</span>
        </div>
      )}
    </div>
  );
};
