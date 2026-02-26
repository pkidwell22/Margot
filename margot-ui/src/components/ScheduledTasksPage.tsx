import { useState, useEffect, useCallback, useRef } from 'react';
import {
  fetchScheduledTasks,
  createScheduledTask,
  deleteScheduledTask,
  pauseScheduledTask,
  resumeScheduledTask,
  runScheduledTask,
  getScheduledTask,
  type ScheduledTask,
  type TaskListResponse,
  type TaskExecution,
  type CreateTaskRequest,
} from '../services/scheduledTasksApi';

const STATUS_COLORS: Record<string, string> = {
  active: 'var(--accent-green, #22c55e)',
  paused: '#f59e0b',
  failed: '#dc2626',
  completed: '#6b7280',
};

const SCHEDULE_MODES = [
  { value: 'once', label: 'Once' },
  { value: 'daily', label: 'Daily' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'interval', label: 'Interval' },
];

const DAYS_OF_WEEK = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

function formatRelativeTime(iso: string | null): string {
  if (!iso) return '—';
  const date = new Date(iso);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);

  if (diffMins < 1) return 'Just now';
  if (diffMins < 60) return `${diffMins}m ago`;
  const diffHours = Math.floor(diffMins / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 7) return `${diffDays}d ago`;

  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

function formatFutureTime(iso: string | null): string {
  if (!iso) return '—';
  const date = new Date(iso);
  const now = new Date();
  const diffMs = date.getTime() - now.getTime();

  if (diffMs < 0) return 'Overdue';
  const diffMins = Math.floor(diffMs / 60000);
  if (diffMins < 60) return `In ${diffMins}m`;
  const diffHours = Math.floor(diffMins / 60);
  if (diffHours < 24) return `In ${diffHours}h`;

  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

function formatDuration(ms: number | null): string {
  if (ms == null) return '—';
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

// ── CreateTaskModal ──

function CreateTaskModal({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [scheduleMode, setScheduleMode] = useState('daily');
  const [timeOfDay, setTimeOfDay] = useState('09:00');
  const [dayOfWeek, setDayOfWeek] = useState(0);
  const [dayOfMonth, setDayOfMonth] = useState(1);
  const [intervalMinutes, setIntervalMinutes] = useState(60);
  const [dueAt, setDueAt] = useState('');
  const [prompt, setPrompt] = useState('');
  const [notifyOnFailure, setNotifyOnFailure] = useState(true);
  const [notifyOnSuccess, setNotifyOnSuccess] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async () => {
    if (!name.trim() || !prompt.trim()) {
      setError('Name and prompt are required');
      return;
    }
    setError('');
    setSubmitting(true);

    const req: CreateTaskRequest = {
      name: name.trim(),
      description: description.trim() || undefined,
      schedule_mode: scheduleMode,
      prompt: prompt.trim(),
      notify_on_failure: notifyOnFailure,
      notify_on_success: notifyOnSuccess,
    };

    if (scheduleMode === 'once' && dueAt) req.due_at = new Date(dueAt).toISOString();
    if (['daily', 'weekly', 'monthly'].includes(scheduleMode)) req.time_of_day = timeOfDay;
    if (scheduleMode === 'weekly') req.day_of_week = dayOfWeek;
    if (scheduleMode === 'monthly') req.day_of_month = dayOfMonth;
    if (scheduleMode === 'interval') req.interval_minutes = intervalMinutes;

    try {
      await createScheduledTask(req);
      onCreated();
      onClose();
    } catch (e: any) {
      setError(e.message || 'Failed to create task');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="st-modal-overlay" onClick={onClose}>
      <div className="st-modal" onClick={(e) => e.stopPropagation()}>
        <div className="st-modal-header">
          <h2>New Scheduled Task</h2>
          <button className="st-modal-close" onClick={onClose}>&times;</button>
        </div>

        <div className="st-modal-body">
          {error && <div className="st-modal-error">{error}</div>}

          <label className="st-form-label">
            Name <span className="st-required">*</span>
            <input type="text" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Daily Analytics Report" />
          </label>

          <label className="st-form-label">
            Description
            <input type="text" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Brief description (optional)" />
          </label>

          <label className="st-form-label">
            Schedule
            <select value={scheduleMode} onChange={(e) => setScheduleMode(e.target.value)}>
              {SCHEDULE_MODES.map((m) => (
                <option key={m.value} value={m.value}>{m.label}</option>
              ))}
            </select>
          </label>

          {scheduleMode === 'once' && (
            <label className="st-form-label">
              Date & Time
              <input type="datetime-local" value={dueAt} onChange={(e) => setDueAt(e.target.value)} />
            </label>
          )}

          {['daily', 'weekly', 'monthly'].includes(scheduleMode) && (
            <label className="st-form-label">
              Time of Day
              <input type="time" value={timeOfDay} onChange={(e) => setTimeOfDay(e.target.value)} />
            </label>
          )}

          {scheduleMode === 'weekly' && (
            <label className="st-form-label">
              Day of Week
              <select value={dayOfWeek} onChange={(e) => setDayOfWeek(Number(e.target.value))}>
                {DAYS_OF_WEEK.map((d, i) => (
                  <option key={i} value={i}>{d}</option>
                ))}
              </select>
            </label>
          )}

          {scheduleMode === 'monthly' && (
            <label className="st-form-label">
              Day of Month
              <select value={dayOfMonth} onChange={(e) => setDayOfMonth(Number(e.target.value))}>
                {Array.from({ length: 28 }, (_, i) => (
                  <option key={i + 1} value={i + 1}>{i + 1}</option>
                ))}
              </select>
            </label>
          )}

          {scheduleMode === 'interval' && (
            <label className="st-form-label">
              Interval (minutes)
              <input type="number" min={1} value={intervalMinutes} onChange={(e) => setIntervalMinutes(Number(e.target.value))} />
            </label>
          )}

          <label className="st-form-label">
            Prompt <span className="st-required">*</span>
            <textarea
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="What should Margot do?"
              rows={4}
            />
          </label>

          <div className="st-form-toggles">
            <label className="st-toggle-label">
              <input type="checkbox" checked={notifyOnFailure} onChange={(e) => setNotifyOnFailure(e.target.checked)} />
              Notify on failure
            </label>
            <label className="st-toggle-label">
              <input type="checkbox" checked={notifyOnSuccess} onChange={(e) => setNotifyOnSuccess(e.target.checked)} />
              Notify on success
            </label>
          </div>
        </div>

        <div className="st-modal-footer">
          <button className="st-btn-secondary" onClick={onClose}>Cancel</button>
          <button className="st-btn-primary" onClick={handleSubmit} disabled={submitting}>
            {submitting ? 'Creating...' : 'Create Task'}
          </button>
        </div>
      </div>
    </div>
  );
}

// ── TaskDetailPanel ──

function TaskDetailPanel({ task, onClose }: { task: ScheduledTask; onClose: () => void }) {
  const [detail, setDetail] = useState<ScheduledTask | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await getScheduledTask(task.id);
        if (!cancelled) setDetail(data);
      } catch {
        if (!cancelled) setDetail(task);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [task.id]);

  const executions = detail?.executions || [];

  return (
    <div className="st-detail-panel">
      <div className="st-detail-header">
        <div>
          <h3>{task.name}</h3>
          {task.description && <p className="st-detail-desc">{task.description}</p>}
        </div>
        <button className="st-modal-close" onClick={onClose}>&times;</button>
      </div>

      <div className="st-detail-info">
        <div className="st-detail-row">
          <span className="st-detail-label">Schedule</span>
          <span>{task.schedule_display}</span>
        </div>
        <div className="st-detail-row">
          <span className="st-detail-label">Status</span>
          <span style={{ color: STATUS_COLORS[task.status] }}>{task.status.charAt(0).toUpperCase() + task.status.slice(1)}</span>
        </div>
        <div className="st-detail-row">
          <span className="st-detail-label">Runs</span>
          <span>{task.run_count} ({task.error_count} errors)</span>
        </div>
        {task.last_error && (
          <div className="st-detail-row st-detail-error">
            <span className="st-detail-label">Last Error</span>
            <span>{task.last_error}</span>
          </div>
        )}
        <div className="st-detail-row">
          <span className="st-detail-label">Prompt</span>
          <span className="st-detail-prompt">{task.prompt}</span>
        </div>
      </div>

      <div className="st-detail-executions">
        <h4>Execution History</h4>
        {loading ? (
          <p className="st-detail-loading">Loading...</p>
        ) : executions.length === 0 ? (
          <p className="st-detail-empty">No executions yet</p>
        ) : (
          <div className="st-exec-list">
            {executions.map((exec: TaskExecution) => (
              <div key={exec.id} className="st-exec-item">
                <div className="st-exec-header">
                  <span
                    className="st-exec-status"
                    style={{
                      color: exec.status === 'ok' ? '#22c55e' : exec.status === 'timeout' ? '#f59e0b' : '#dc2626',
                    }}
                  >
                    {exec.status.toUpperCase()}
                  </span>
                  <span className="st-exec-duration">{formatDuration(exec.duration_ms)}</span>
                  <span className="st-exec-time">{formatRelativeTime(exec.started_at)}</span>
                </div>
                {exec.summary && <p className="st-exec-summary">{exec.summary}</p>}
                {exec.error && <p className="st-exec-error">{exec.error}</p>}
                <div className="st-exec-meta">
                  {exec.tool_calls > 0 && <span>{exec.tool_calls} tool calls</span>}
                  {exec.iterations > 0 && <span>{exec.iterations} iterations</span>}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Main Page ──

export function ScheduledTasksPage() {
  const [tasks, setTasks] = useState<ScheduledTask[]>([]);
  const [counts, setCounts] = useState({ active: 0, paused: 0, failed: 0, completed: 0 });
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedTask, setSelectedTask] = useState<ScheduledTask | null>(null);
  const [menuOpenId, setMenuOpenId] = useState<string | null>(null);
  const pollRef = useRef<number>();

  const loadTasks = useCallback(async () => {
    try {
      const data: TaskListResponse = await fetchScheduledTasks();
      setTasks(data.tasks);
      setCounts(data.counts);
    } catch (e) {
      console.error('Failed to load tasks:', e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadTasks();
    pollRef.current = window.setInterval(loadTasks, 30000);
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, [loadTasks]);

  const filtered = tasks.filter(
    (t) =>
      t.name.toLowerCase().includes(search.toLowerCase()) ||
      (t.description || '').toLowerCase().includes(search.toLowerCase())
  );

  const handlePauseResume = async (task: ScheduledTask) => {
    try {
      if (task.status === 'active') {
        await pauseScheduledTask(task.id);
      } else {
        await resumeScheduledTask(task.id);
      }
      loadTasks();
    } catch (e) {
      console.error('Pause/resume failed:', e);
    }
    setMenuOpenId(null);
  };

  const handleRunNow = async (task: ScheduledTask) => {
    try {
      await runScheduledTask(task.id);
      loadTasks();
    } catch (e) {
      console.error('Run now failed:', e);
    }
    setMenuOpenId(null);
  };

  const handleDelete = async (task: ScheduledTask) => {
    if (!confirm(`Delete "${task.name}"? This cannot be undone.`)) return;
    try {
      await deleteScheduledTask(task.id);
      if (selectedTask?.id === task.id) setSelectedTask(null);
      loadTasks();
    } catch (e) {
      console.error('Delete failed:', e);
    }
    setMenuOpenId(null);
  };

  return (
    <div className="scheduled-tasks-page">
      {/* Header */}
      <div className="st-header">
        <div className="st-header-left">
          <h1 className="st-title">Scheduled Tasks</h1>
          <p className="st-subtitle">Automate recurring actions with scheduled tasks</p>
        </div>
        <button className="st-new-task-btn" onClick={() => setShowCreateModal(true)}>+ New Task</button>
      </div>

      {/* Divider */}
      <div className="st-divider" />

      {/* Stats + Search */}
      <div className="st-stats-bar">
        <div className="st-stats">
          <span className="st-stat">
            <span className="st-stat-count" style={{ color: STATUS_COLORS.active }}>{counts.active}</span>
            <span className="st-stat-label">Active</span>
          </span>
          <span className="st-stat">
            <span className="st-stat-count" style={{ color: STATUS_COLORS.paused }}>{counts.paused}</span>
            <span className="st-stat-label">Paused</span>
          </span>
          <span className="st-stat">
            <span className="st-stat-count" style={{ color: STATUS_COLORS.failed }}>{counts.failed}</span>
            <span className="st-stat-label">Failed</span>
          </span>
          <span className="st-stat">
            <span className="st-stat-count">{tasks.length}</span>
            <span className="st-stat-label">Total</span>
          </span>
        </div>
        <div className="st-search">
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
            <path d="M7 12C9.76142 12 12 9.76142 12 7C12 4.23858 9.76142 2 7 2C4.23858 2 2 4.23858 2 7C2 9.76142 4.23858 12 7 12Z" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
            <path d="M14 14L10.5 10.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
          <input
            type="text"
            placeholder="Search tasks..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      {/* Content area */}
      <div className="st-content">
        {/* Table */}
        <div className={`st-table ${selectedTask ? 'st-table-narrow' : ''}`}>
          <div className="st-table-header">
            <span className="st-col st-col-name">TASK NAME</span>
            <span className="st-col st-col-schedule">SCHEDULE</span>
            <span className="st-col st-col-status">STATUS</span>
            <span className="st-col st-col-lastrun">LAST RUN</span>
            <span className="st-col st-col-nextrun">NEXT RUN</span>
            <span className="st-col st-col-actions" />
          </div>

          <div className="st-table-body">
            {loading ? (
              <div className="st-loading">Loading tasks...</div>
            ) : filtered.length === 0 ? (
              <div className="st-empty">
                {tasks.length === 0 ? 'No scheduled tasks yet. Create one to get started.' : 'No tasks match your search.'}
              </div>
            ) : (
              filtered.map((task, i) => (
                <div
                  key={task.id}
                  className={`st-row ${i % 2 === 0 ? 'st-row-alt' : ''} ${selectedTask?.id === task.id ? 'st-row-selected' : ''}`}
                  onClick={() => setSelectedTask(task)}
                >
                  <div className="st-col st-col-name">
                    <span className="st-task-name">
                      {task.is_running && <span className="st-running-dot" title="Running" />}
                      {task.name}
                    </span>
                    <span className="st-task-desc">{task.description || ''}</span>
                  </div>
                  <span className="st-col st-col-schedule">{task.schedule_display}</span>
                  <span className="st-col st-col-status">
                    <span className="st-status-text" style={{ color: STATUS_COLORS[task.status] }}>
                      {task.status.charAt(0).toUpperCase() + task.status.slice(1)}
                    </span>
                  </span>
                  <span className="st-col st-col-lastrun">{formatRelativeTime(task.last_run_at)}</span>
                  <span className="st-col st-col-nextrun">{formatFutureTime(task.next_run_at)}</span>
                  <span className="st-col st-col-actions" onClick={(e) => e.stopPropagation()}>
                    <div className="st-menu-wrapper">
                      <button
                        className="st-menu-btn"
                        title="Options"
                        onClick={() => setMenuOpenId(menuOpenId === task.id ? null : task.id)}
                      >
                        &bull;&bull;&bull;
                      </button>
                      {menuOpenId === task.id && (
                        <div className="st-dropdown-menu">
                          <button onClick={() => handlePauseResume(task)}>
                            {task.status === 'active' ? 'Pause' : 'Resume'}
                          </button>
                          <button onClick={() => handleRunNow(task)}>Run Now</button>
                          <button className="st-delete-btn" onClick={() => handleDelete(task)}>Delete</button>
                        </div>
                      )}
                    </div>
                  </span>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Detail panel */}
        {selectedTask && (
          <TaskDetailPanel task={selectedTask} onClose={() => setSelectedTask(null)} />
        )}
      </div>

      {/* Create modal */}
      {showCreateModal && (
        <CreateTaskModal onClose={() => setShowCreateModal(false)} onCreated={loadTasks} />
      )}
    </div>
  );
}
