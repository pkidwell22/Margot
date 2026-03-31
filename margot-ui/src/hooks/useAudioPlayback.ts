/**
 * Audio playback hook using Web Audio API for TTS
 * Handles queueing and sequential playback of audio chunks
 */
import { useState, useEffect, useRef, useCallback } from 'react';
import { logger } from '../utils/logger';

interface UseAudioPlayback {
  playAudioChunk: (base64Audio: string) => Promise<void>;
  playWithBrowserTTS: (text: string, speed?: number) => void;
  stopPlayback: () => void;
  isPlaying: boolean;
  audioQueue: number;
}

export const useAudioPlayback = (): UseAudioPlayback => {
  const [isPlaying, setIsPlaying] = useState(false);
  const [audioQueue, setAudioQueue] = useState(0);

  // Refs for Web Audio API
  const audioContextRef = useRef<AudioContext | null>(null);
  const sourceNodesRef = useRef<AudioBufferSourceNode[]>([]);
  const audioQueueRef = useRef<AudioBuffer[]>([]);
  const isPlayingRef = useRef(false);

  // Initialize AudioContext
  useEffect(() => {
    // Create AudioContext on mount
    const AudioContextClass = window.AudioContext || (window as any).webkitAudioContext;
    if (AudioContextClass) {
      audioContextRef.current = new AudioContextClass();
    } else {
      logger.error('[Audio] Web Audio API not supported');
    }

    // Cleanup on unmount
    return () => {
      // Stop all playing audio
      sourceNodesRef.current.forEach(node => {
        try {
          node.stop();
        } catch {
          // Ignore if already stopped
        }
      });
      sourceNodesRef.current = [];

      // Close audio context
      if (audioContextRef.current?.state !== 'closed') {
        audioContextRef.current?.close();
      }
    };
  }, []);

  // Play queued audio buffers sequentially
  const playQueue = useCallback(async () => {
    if (isPlayingRef.current || audioQueueRef.current.length === 0) {
      return;
    }

    isPlayingRef.current = true;
    setIsPlaying(true);

    const audioContext = audioContextRef.current;
    if (!audioContext) {
      logger.error('[Audio] AudioContext not initialized');
      isPlayingRef.current = false;
      setIsPlaying(false);
      return;
    }

    // Resume context if suspended (required on some browsers)
    if (audioContext.state === 'suspended') {
      await audioContext.resume();
    }

    while (audioQueueRef.current.length > 0) {
      const audioBuffer = audioQueueRef.current.shift();
      if (!audioBuffer) continue;

      setAudioQueue(audioQueueRef.current.length);

      // Create source node
      const source = audioContext.createBufferSource();
      source.buffer = audioBuffer;
      source.connect(audioContext.destination);

      sourceNodesRef.current.push(source);

      // Play and wait for completion
      await new Promise<void>((resolve) => {
        source.onended = () => {
          // Remove from active sources
          const index = sourceNodesRef.current.indexOf(source);
          if (index > -1) {
            sourceNodesRef.current.splice(index, 1);
          }
          resolve();
        };

        source.start(0);
      });
    }

    isPlayingRef.current = false;
    setIsPlaying(false);
    setAudioQueue(0);
  }, []);

  // Decode and queue base64 audio
  const playAudioChunk = useCallback(async (base64Audio: string) => {
    const audioContext = audioContextRef.current;
    if (!audioContext) {
      logger.error('[Audio] AudioContext not initialized');
      return;
    }

    try {
      // Decode base64 to ArrayBuffer
      const binaryString = atob(base64Audio);
      const bytes = new Uint8Array(binaryString.length);
      for (let i = 0; i < binaryString.length; i++) {
        bytes[i] = binaryString.charCodeAt(i);
      }
      const arrayBuffer = bytes.buffer;

      // Decode audio data
      const audioBuffer = await audioContext.decodeAudioData(arrayBuffer);

      // Add to queue
      audioQueueRef.current.push(audioBuffer);
      setAudioQueue(audioQueueRef.current.length);

      // Start playback if not already playing
      if (!isPlayingRef.current) {
        playQueue();
      }
    } catch (error) {
      logger.error('[Audio] Failed to decode audio chunk:', error);
    }
  }, [playQueue]);

  // Fallback to browser TTS (SpeechSynthesis API)
  const playWithBrowserTTS = useCallback((text: string, speed: number = 1.0) => {
    if (!('speechSynthesis' in window)) {
      logger.error('[Audio] SpeechSynthesis not supported');
      return;
    }

    // Cancel any ongoing speech
    window.speechSynthesis.cancel();

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = speed;
    utterance.volume = 1.0;

    // Get English voice if available
    const voices = window.speechSynthesis.getVoices();
    const preferredVoice = voices.find(v =>
      v.lang.startsWith('en') && v.localService
    );
    if (preferredVoice) {
      utterance.voice = preferredVoice;
    }

    // Track playing state
    utterance.onstart = () => {
      setIsPlaying(true);
    };
    utterance.onend = () => {
      setIsPlaying(false);
    };
    utterance.onerror = (error) => {
      logger.error('[Audio] Browser TTS error:', error);
      setIsPlaying(false);
    };

    window.speechSynthesis.speak(utterance);
  }, []);

  // Stop all playback
  const stopPlayback = useCallback(() => {
    // Stop all Web Audio sources
    sourceNodesRef.current.forEach(node => {
      try {
        node.stop();
      } catch {
        // Ignore if already stopped
      }
    });
    sourceNodesRef.current = [];

    // Clear queue
    audioQueueRef.current = [];
    setAudioQueue(0);

    // Stop browser TTS
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }

    isPlayingRef.current = false;
    setIsPlaying(false);
  }, []);

  return {
    playAudioChunk,
    playWithBrowserTTS,
    stopPlayback,
    isPlaying,
    audioQueue,
  };
};
