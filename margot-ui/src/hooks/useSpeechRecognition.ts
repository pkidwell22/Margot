/**
 * Speech recognition hook using Web Speech API for STT
 * Provides continuous listening with interim results
 */
import { useState, useEffect, useRef, useCallback } from 'react';
import { logger } from '../utils/logger';

interface UseSpeechRecognition {
  isListening: boolean;
  transcript: string;
  interimTranscript: string;
  startListening: () => void;
  stopListening: () => void;
  resetTranscript: () => void;
  isSupported: boolean;
  error: string | null;
}

// Type definitions for Web Speech API
interface SpeechRecognitionEvent extends Event {
  results: SpeechRecognitionResultList;
  resultIndex: number;
}

interface SpeechRecognitionResultList {
  length: number;
  item(index: number): SpeechRecognitionResult;
  [index: number]: SpeechRecognitionResult;
}

interface SpeechRecognitionResult {
  length: number;
  item(index: number): SpeechRecognitionAlternative;
  [index: number]: SpeechRecognitionAlternative;
  isFinal: boolean;
}

interface SpeechRecognitionAlternative {
  transcript: string;
  confidence: number;
}

interface SpeechRecognitionErrorEvent extends Event {
  error: string;
  message: string;
}

export const useSpeechRecognition = (): UseSpeechRecognition => {
  const [isListening, setIsListening] = useState(false);
  const [transcript, setTranscript] = useState('');
  const [interimTranscript, setInterimTranscript] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [isSupported, setIsSupported] = useState(false);

  const recognitionRef = useRef<any>(null);
  const finalTranscriptRef = useRef('');

  // Check browser support
  useEffect(() => {
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    if (SpeechRecognition) {
      setIsSupported(true);

      // Initialize recognition
      const recognition = new SpeechRecognition();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = 'en-US';
      recognition.maxAlternatives = 1;

      // Handle results
      recognition.onresult = (event: SpeechRecognitionEvent) => {
        let interim = '';
        let final = finalTranscriptRef.current;

        for (let i = event.resultIndex; i < event.results.length; i++) {
          const result = event.results[i];
          const transcriptText = result[0].transcript;

          if (result.isFinal) {
            final += transcriptText + ' ';
          } else {
            interim += transcriptText;
          }
        }

        finalTranscriptRef.current = final;
        setTranscript(final.trim());
        setInterimTranscript(interim);
      };

      // Handle errors
      recognition.onerror = (event: SpeechRecognitionErrorEvent) => {
        logger.error('[STT] Recognition error:', event.error);

        switch (event.error) {
          case 'no-speech':
            setError('No speech detected. Please try again.');
            break;
          case 'audio-capture':
            setError('Microphone not available.');
            break;
          case 'not-allowed':
            setError('Microphone permission denied.');
            break;
          case 'network':
            setError('Network error occurred.');
            break;
          default:
            setError(`Recognition error: ${event.error}`);
        }

        setIsListening(false);
      };

      // Handle end
      recognition.onend = () => {
        logger.info('[STT] Recognition ended');
        setIsListening(false);
      };

      // Handle start
      recognition.onstart = () => {
        logger.info('[STT] Recognition started');
        setIsListening(true);
        setError(null);
      };

      recognitionRef.current = recognition;
    } else {
      setIsSupported(false);
      logger.warn('[STT] SpeechRecognition not supported in this browser');
    }

    // Cleanup
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // Ignore if already stopped
        }
      }
    };
  }, []);

  const startListening = useCallback(async () => {
    if (!recognitionRef.current) {
      setError('Speech recognition not available');
      return;
    }

    // Request microphone permission through getUserMedia
    // This triggers the browser/webview permission dialog
    try {
      logger.info('[STT] Requesting microphone permission...');
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        }
      });

      // Stop the stream immediately - we just needed permission
      stream.getTracks().forEach(track => track.stop());
      logger.info('[STT] Microphone permission granted');

      // Small delay to ensure permission is fully granted
      await new Promise(resolve => setTimeout(resolve, 100));
    } catch (permError: any) {
      logger.error('[STT] Microphone permission error:', permError);

      if (permError.name === 'NotAllowedError') {
        setError('Microphone access denied. Click "Allow" when prompted, or check System Preferences > Privacy & Security > Microphone.');
      } else if (permError.name === 'NotFoundError') {
        setError('No microphone found. Please connect a microphone.');
      } else {
        setError(`Microphone error: ${permError.message}`);
      }
      return;
    }

    try {
      // Reset error
      setError(null);

      // Start recognition
      recognitionRef.current.start();
      logger.info('[STT] Starting speech recognition...');
    } catch (e: any) {
      logger.error('[STT] Failed to start recognition:', e);
      if (e.name === 'InvalidStateError') {
        // Already running, try stopping and restarting
        try {
          recognitionRef.current.stop();
          setTimeout(() => {
            recognitionRef.current?.start();
          }, 100);
        } catch {
          setError('Failed to start speech recognition');
        }
      } else {
        setError('Failed to start speech recognition');
      }
    }
  }, []);

  const stopListening = useCallback(() => {
    if (!recognitionRef.current) return;

    try {
      recognitionRef.current.stop();
      logger.info('[STT] Stopping speech recognition...');
    } catch (e) {
      logger.error('[STT] Failed to stop recognition:', e);
    }
  }, []);

  const resetTranscript = useCallback(() => {
    finalTranscriptRef.current = '';
    setTranscript('');
    setInterimTranscript('');
  }, []);

  return {
    isListening,
    transcript,
    interimTranscript,
    startListening,
    stopListening,
    resetTranscript,
    isSupported,
    error,
  };
};
