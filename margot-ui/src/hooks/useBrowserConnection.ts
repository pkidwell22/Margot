/**
 * Hook to monitor Chrome CDP connection status.
 * Polls /api/browser/status to check if Chrome is connected for browser automation.
 */

import { useState, useEffect, useCallback } from 'react';
import { API_BASE_URL } from '../config/api';
import { logger } from '../utils/logger';

const STATUS_URL = `${API_BASE_URL}/api/browser/status`;
const POLL_INTERVAL = 5000; // Poll every 5 seconds

export interface BrowserConnectionStatus {
  connected: boolean;
  browser?: string;
  tabCount?: number;
  activeTab?: {
    title: string;
    url: string;
  };
  message?: string;
  instructions?: string[];
  tip?: string;
}

export interface UseBrowserConnectionResult {
  status: BrowserConnectionStatus;
  isLoading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
}

export function useBrowserConnection(enabled: boolean = true): UseBrowserConnectionResult {
  const [status, setStatus] = useState<BrowserConnectionStatus>({ connected: false });
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const checkStatus = useCallback(async () => {
    if (!enabled) return;

    setIsLoading(true);
    setError(null);

    try {
      const response = await fetch(STATUS_URL);
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }
      const data = await response.json();
      setStatus(data);
    } catch (err) {
      logger.error('[useBrowserConnection] Failed to check status:', err);
      setError(err instanceof Error ? err.message : 'Failed to check connection');
      setStatus({ connected: false });
    } finally {
      setIsLoading(false);
    }
  }, [enabled]);

  // Initial check and polling
  useEffect(() => {
    if (!enabled) {
      setStatus({ connected: false });
      return;
    }

    // Initial check
    checkStatus();

    // Set up polling
    const interval = setInterval(checkStatus, POLL_INTERVAL);

    return () => clearInterval(interval);
  }, [enabled, checkStatus]);

  return {
    status,
    isLoading,
    error,
    refresh: checkStatus,
  };
}

export default useBrowserConnection;
