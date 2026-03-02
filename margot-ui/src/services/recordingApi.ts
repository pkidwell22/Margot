/**
 * Recording API Client (Teach Margot)
 *
 * REST endpoints for recording lifecycle: start, stop, save, cancel, status.
 */

import { getUserId } from '../utils/userManager';
import { API_URL } from '../config/api';

const API_BASE_URL = API_URL;

export interface RecordingStartResponse {
  success: boolean;
  session_id?: string;
  flow_name?: string;
  message?: string;
  error?: string;
  active_session?: string;
}

export interface RecordingStep {
  action: string;
  selector?: string;
  value?: string;
  [key: string]: unknown;
}

export interface RecordingStopResponse {
  success: boolean;
  session_id?: string;
  flow_name?: string;
  skill_name?: string;
  raw_event_count?: number;
  steps?: RecordingStep[];
  anchors?: string[];
  placeholders_detected?: string[];
  auto_checkpoints?: Array<{ after_step: number; name: string; reason: string }>;
  metadata?: {
    duration_seconds?: number;
    start_url?: string;
    stop_url?: string;
  };
  error?: string;
  message?: string;
}

export interface RecordingSaveResponse {
  success: boolean;
  flow_name?: string;
  skill_path?: string;
  version?: number;
  previous_version_archived?: boolean;
  error?: string;
  message?: string;
}

export interface RecordingStatusResponse {
  active: boolean;
  session_id?: string;
  flow_name?: string;
  event_count?: number;
  duration_seconds?: number;
  current_url?: string;
  last_session?: {
    session_id: string;
    status: string;
    completed_at?: string;
  };
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }
  return response.json();
}

export const recordingApi = {
  async start(flowName: string, skillName: string, targetUrl?: string): Promise<RecordingStartResponse> {
    const response = await fetch(`${API_BASE_URL}/recording/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        user_id: getUserId(),
        flow_name: flowName,
        skill_name: skillName,
        target_url: targetUrl || null,
      }),
    });
    return handleResponse(response);
  },

  async stop(): Promise<RecordingStopResponse> {
    const userId = getUserId();
    const response = await fetch(`${API_BASE_URL}/recording/stop?user_id=${encodeURIComponent(userId)}`, {
      method: 'POST',
    });
    return handleResponse(response);
  },

  async save(params: {
    sessionId?: string;
    steps: RecordingStep[];
    anchors: string[];
    flowName?: string;
    skillName?: string;
    checkpoints?: Array<Record<string, unknown>>;
    scope?: string;
    dryRunBeforeSubmit?: boolean;
    priority?: number;
    order?: number;
  }): Promise<RecordingSaveResponse> {
    const response = await fetch(`${API_BASE_URL}/recording/save`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        user_id: getUserId(),
        session_id: params.sessionId || null,
        steps: params.steps,
        anchors: params.anchors,
        flow_name: params.flowName || null,
        skill_name: params.skillName || null,
        checkpoints: params.checkpoints || null,
        scope: params.scope || 'page',
        dry_run_before_submit: params.dryRunBeforeSubmit || false,
        priority: params.priority || 999,
        order: params.order || 999,
      }),
    });
    return handleResponse(response);
  },

  async cancel(): Promise<{ success: boolean; session_id?: string; events_discarded?: number; error?: string }> {
    const userId = getUserId();
    const response = await fetch(`${API_BASE_URL}/recording/cancel?user_id=${encodeURIComponent(userId)}`, {
      method: 'POST',
    });
    return handleResponse(response);
  },

  async status(): Promise<RecordingStatusResponse> {
    const response = await fetch(`${API_BASE_URL}/recording/status`);
    return handleResponse(response);
  },
};
