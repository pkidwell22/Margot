/**
 * Voice input button with speech recognition
 */
import { useEffect } from 'react';
import { useSpeechRecognition } from '../hooks/useSpeechRecognition';

interface VoiceInputButtonProps {
  onTranscript: (text: string) => void;
  disabled?: boolean;
  autoSend?: boolean;
}

export const VoiceInputButton = ({
  onTranscript,
  disabled = false,
  autoSend: _autoSend = false,
}: VoiceInputButtonProps) => {
  const {
    isListening,
    transcript,
    interimTranscript,
    startListening,
    stopListening,
    resetTranscript,
    isSupported,
    error,
  } = useSpeechRecognition();

  // Handle transcript changes
  useEffect(() => {
    if (transcript && !isListening) {
      // Final transcript received
      onTranscript(transcript);
      resetTranscript();
    }
  }, [transcript, isListening, onTranscript, resetTranscript]);

  if (!isSupported) {
    return null; // Don't show button if not supported
  }

  const handleClick = () => {
    if (isListening) {
      stopListening();
    } else {
      resetTranscript();
      startListening();
    }
  };

  return (
    <div className="voice-input-container">
      <button
        type="button"
        onClick={handleClick}
        disabled={disabled}
        className={`voice-input-button ${isListening ? 'listening' : ''}`}
        title={isListening ? 'Stop listening' : 'Start voice input'}
      >
        {isListening ? (
          <svg
            className="voice-icon pulse"
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          >
            <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
            <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
            <line x1="12" y1="19" x2="12" y2="23" />
            <line x1="8" y1="23" x2="16" y2="23" />
          </svg>
        ) : (
          <svg
            className="voice-icon"
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          >
            <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
            <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
            <line x1="12" y1="19" x2="12" y2="23" />
            <line x1="8" y1="23" x2="16" y2="23" />
          </svg>
        )}
      </button>

      {/* Show interim transcript while listening */}
      {isListening && interimTranscript && (
        <div className="voice-interim-transcript">
          <span className="listening-indicator">Listening...</span>
          <span className="interim-text">{interimTranscript}</span>
        </div>
      )}

      {/* Show error if any */}
      {error && (
        <div className="voice-error">
          {error}
        </div>
      )}
    </div>
  );
};
