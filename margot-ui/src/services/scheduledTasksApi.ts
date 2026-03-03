import { getUserId } from '../utils/userManager';
import { API_URL } from '../config/api';

const API_BASE_URL = API_URL;

export interface ScheduledTask {
  id: string;
  name: string;
  description: string | null;
  schedule_mode: string;
  schedule_display: string;
  status: 'active' | 'paused' | 'failed' | 'completed';
  is_running: boolean;
  prompt: string;
  tool_allowlist: string[] | null;
  max_iterations: number;
  timeout_seconds: number;
  timezone: string;
  due_at: string | null;
  time_of_day: string | null;
  day_of_week: number | null;
  day_of_month: number | null;
  interval_minutes: number | null;
  cron_expression: string | null;
  last_run_at: string | null;
  last_run_status: string | null;
  last_run_summary: string | null;
  last_error: string | null;
  next_run_at: string | null;
  run_count: number;
  error_count: number;
  consecutive_errors: number;
  notify_on_failure: boolean;
  notify_on_success: boolean;
  tags: string[];
  metadata: Record<string, unknown>;
  cancellation_requested_at: string | null;
  // V2 fields
  execution_preset: string;
  continuation_enabled: boolean;
  max_total_runtime_seconds: number | null;
  current_execution_id: string | null;
  lease_expires_at: string | null;
  runtime_needs_upgrade: boolean;
  created_at: string;
  updated_at: string;
  executions?: TaskExecution[];
}

export interface TaskExecution {
  id: string;
  task_id: string;
  status: 'ok' | 'error' | 'timeout' | 'cancelled';
  summary: string | null;
  error: string | null;
  tool_calls: number;
  iterations: number;
  duration_ms: number | null;
  notification_sent: boolean;
  notification_type: string | null;
  // V2 fields
  slice_count: number;
  continuation_count: number;
  max_runtime_reached: boolean;
  run_diagnostics?: {
    execution_id?: string;
    status?: string;
    duration_ms?: number;
    tool_calls?: number;
    iterations?: number;
    task_tags?: string[];
    auto_derived_tags?: string[];
    injected_skills?: string[];
    available_skills?: string[];
    skill_context_chars?: number;
  };
  started_at: string;
  completed_at: string | null;
  created_at: string;
}

export interface TaskListResponse {
  tasks: ScheduledTask[];
  total: number;
  counts: {
    active: number;
    paused: number;
    failed: number;
    completed: number;
  };
}

export interface CreateTaskRequest {
  name: string;
  description?: string;
  schedule_mode: string;
  due_at?: string;
  time_of_day?: string;
  day_of_week?: number;
  day_of_month?: number;
  interval_minutes?: number;
  cron_expression?: string;
  timezone?: string;
  prompt: string;
  tool_allowlist?: string[];
  max_iterations?: number;
  timeout_seconds?: number;
  notify_on_failure?: boolean;
  notify_on_success?: boolean;
  tags?: string[];
  execution_preset?: string;
  continuation_enabled?: boolean;
  max_total_runtime_seconds?: number;
}

export interface UpdateTaskRequest {
  name?: string;
  description?: string;
  schedule_mode?: string;
  due_at?: string;
  time_of_day?: string;
  day_of_week?: number;
  day_of_month?: number;
  interval_minutes?: number;
  cron_expression?: string;
  timezone?: string;
  prompt?: string;
  notify_on_failure?: boolean;
  notify_on_success?: boolean;
  tags?: string[];
  execution_preset?: string;
  continuation_enabled?: boolean;
  max_total_runtime_seconds?: number;
}

type HttpError = Error & { status?: number };

async function getErrorDetail(response: Response): Promise<string> {
  let detail = response.statusText;
  try {
    const payload = await response.json();
    if (payload?.detail && typeof payload.detail === 'string') {
      detail = payload.detail;
    }
  } catch {
    // fallback to statusText
  }
  return detail;
}

export async function fetchScheduledTasks(status?: string): Promise<TaskListResponse> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });
  if (status) params.set('status', status);

  const response = await fetch(`${API_BASE_URL}/scheduled-tasks?${params}`);
  if (!response.ok) {
    const detail = await getErrorDetail(response);
    const error = new Error(`Failed to fetch tasks (${response.status}): ${detail}`) as HttpError;
    error.status = response.status;
    throw error;
  }
  return response.json();
}

export async function createScheduledTask(request: CreateTaskRequest): Promise<ScheduledTask> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/scheduled-tasks?${params}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  });
  if (!response.ok) {
    const detail = await getErrorDetail(response);
    const error = new Error(`Failed to create task (${response.status}): ${detail}`) as HttpError;
    error.status = response.status;
    throw error;
  }
  return response.json();
}

export async function getScheduledTask(id: string): Promise<ScheduledTask> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/scheduled-tasks/${id}?${params}`);
  if (!response.ok) {
    const detail = await getErrorDetail(response);
    throw new Error(`Failed to get task (${response.status}): ${detail}`);
  }
  return response.json();
}

export async function updateScheduledTask(id: string, updates: UpdateTaskRequest): Promise<ScheduledTask> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/scheduled-tasks/${id}?${params}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(updates),
  });
  if (!response.ok) {
    const detail = await getErrorDetail(response);
    throw new Error(`Failed to update task (${response.status}): ${detail}`);
  }
  return response.json();
}

export async function deleteScheduledTask(id: string): Promise<void> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/scheduled-tasks/${id}?${params}`, {
    method: 'DELETE',
  });
  if (!response.ok) {
    const detail = await getErrorDetail(response);
    throw new Error(`Failed to delete task (${response.status}): ${detail}`);
  }
}

export async function pauseScheduledTask(id: string): Promise<ScheduledTask> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/scheduled-tasks/${id}/pause?${params}`, {
    method: 'POST',
  });
  if (!response.ok) {
    const detail = await getErrorDetail(response);
    throw new Error(`Failed to pause task (${response.status}): ${detail}`);
  }
  return response.json();
}

export async function resumeScheduledTask(id: string): Promise<ScheduledTask> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/scheduled-tasks/${id}/resume?${params}`, {
    method: 'POST',
  });
  if (!response.ok) {
    const detail = await getErrorDetail(response);
    throw new Error(`Failed to resume task (${response.status}): ${detail}`);
  }
  return response.json();
}

export interface RunTaskResponse {
  task_id: string;
  execution_id: string | null;
  status: 'started' | 'already_running';
  message: string;
}

export async function runScheduledTask(id: string): Promise<RunTaskResponse> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/scheduled-tasks/${id}/run?${params}`, {
    method: 'POST',
  });
  if (!response.ok) {
    const detail = await getErrorDetail(response);
    throw new Error(`Failed to run task (${response.status}): ${detail}`);
  }
  return response.json();
}

export interface StopTaskResponse {
  task_id: string;
  execution_id: string | null;
  status: 'stop_requested' | 'not_running';
  message: string;
}

export async function stopScheduledTask(id: string): Promise<StopTaskResponse> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_BASE_URL}/scheduled-tasks/${id}/stop?${params}`, {
    method: 'POST',
  });
  if (!response.ok) {
    const detail = await getErrorDetail(response);
    throw new Error(`Failed to stop task (${response.status}): ${detail}`);
  }
  return response.json();
}
