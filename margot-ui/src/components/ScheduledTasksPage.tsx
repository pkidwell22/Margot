import { useState, useEffect, useCallback, useRef } from 'react';
import {
  fetchScheduledTasks,
  createScheduledTask,
  updateScheduledTask,
  deleteScheduledTask,
  pauseScheduledTask,
  resumeScheduledTask,
  runScheduledTask,
  stopScheduledTask,
  getScheduledTask,
  type ScheduledTask,
  type TaskListResponse,
  type TaskExecution,
  type CreateTaskRequest,
} from '../services/scheduledTasksApi';
import { logger } from '../utils/logger';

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

const EXECUTION_PRESETS = [
  { value: 'short', label: 'Short', duration: '~2 min', desc: 'Quick tasks, no continuation', color: '#6b7280' },
  { value: 'standard', label: 'Standard', duration: '10–30 min', desc: 'Most tasks with auto-continuation', color: '#22c55e' },
  { value: 'long', label: 'Long', duration: '30 min–2 hr', desc: 'Complex workflows and research', color: '#f59e0b' },
  { value: 'extended', label: 'Extended', duration: '1–24 hr', desc: 'Maximum limits for long operations', color: '#a855f7' },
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

function normalizeDiagnosticList(values: string[] | undefined): string[] {
  if (!Array.isArray(values)) return [];
  const result: string[] = [];
  const seen = new Set<string>();
  for (const value of values) {
    if (typeof value !== 'string') continue;
    const normalized = value.trim();
    if (!normalized) continue;
    const key = normalized.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(normalized);
  }
  return result;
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
  const [tagsInput, setTagsInput] = useState('');
  const [executionPreset, setExecutionPreset] = useState('standard');
  const [notifyOnFailure, setNotifyOnFailure] = useState(true);
  const [notifyOnSuccess, setNotifyOnSuccess] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [customTimeout, setCustomTimeout] = useState(120);
  const [customIterations, setCustomIterations] = useState(10);
  const [customContinuation, setCustomContinuation] = useState(false);
  const [customMaxRuntime, setCustomMaxRuntime] = useState(1800);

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
      execution_preset: executionPreset,
    };

    const normalizedTags = Array.from(
      new Set(
        tagsInput
          .split(',')
          .map((tag) => tag.trim().toLowerCase())
          .filter(Boolean)
      )
    );
    if (normalizedTags.length > 0) {
      req.tags = normalizedTags;
    }

    if (executionPreset === 'custom') {
      req.timeout_seconds = customTimeout;
      req.max_iterations = customIterations;
      req.continuation_enabled = customContinuation;
      req.max_total_runtime_seconds = customMaxRuntime;
    }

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

          <label className="st-form-label">
            Tags (optional)
            <input
              type="text"
              value={tagsInput}
              onChange={(e) => setTagsInput(e.target.value)}
              placeholder="newsletter, firecrawl"
            />
          </label>

          <div className="st-form-label">
            Execution Preset
            <div className="st-preset-cards">
              {EXECUTION_PRESETS.map((p) => (
                <button
                  key={p.value}
                  type="button"
                  className={`st-preset-card${executionPreset === p.value ? ' st-preset-card-selected' : ''}`}
                  onClick={() => { setExecutionPreset(p.value); setShowAdvanced(false); }}
                >
                  <span className="st-preset-card-label">{p.label}</span>
                  <span className="st-preset-card-duration">{p.duration}</span>
                  <span className="st-preset-card-desc">{p.desc}</span>
                </button>
              ))}
            </div>
          </div>

          <button
            type="button"
            className="st-advanced-toggle"
            onClick={() => setShowAdvanced(!showAdvanced)}
          >
            {showAdvanced ? '— Hide' : '+ Show'} advanced runtime settings
          </button>

          {showAdvanced && (
            <div className="st-advanced-fields">
              <label className="st-form-label">
                Timeout per attempt (seconds)
                <input type="number" min={30} max={7200} value={customTimeout} onChange={(e) => { setCustomTimeout(Number(e.target.value)); setExecutionPreset('custom'); }} />
              </label>
              <label className="st-form-label">
                Max iterations per attempt
                <input type="number" min={1} max={100} value={customIterations} onChange={(e) => { setCustomIterations(Number(e.target.value)); setExecutionPreset('custom'); }} />
              </label>
              <label className="st-toggle-label">
                <input type="checkbox" checked={customContinuation} onChange={(e) => { setCustomContinuation(e.target.checked); setExecutionPreset('custom'); }} />
                Enable continuation (multi-slice)
              </label>
              {customContinuation && (
                <label className="st-form-label">
                  Max total runtime (seconds)
                  <input type="number" min={60} max={86400} value={customMaxRuntime} onChange={(e) => { setCustomMaxRuntime(Number(e.target.value)); setExecutionPreset('custom'); }} />
                </label>
              )}
            </div>
          )}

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

function EditPromptModal({
  task,
  onClose,
  onSaved,
}: {
  task: ScheduledTask;
  onClose: () => void;
  onSaved: (updated: ScheduledTask) => void;
}) {
  const [prompt, setPrompt] = useState(task.prompt || '');
  const [tagsInput, setTagsInput] = useState((task.tags || []).join(', '));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const handleSave = async () => {
    if (!prompt.trim()) {
      setError('Prompt is required');
      return;
    }

    setError('');
    setSaving(true);
    try {
      const normalizedTags = Array.from(
        new Set(
          tagsInput
            .split(',')
            .map((tag) => tag.trim().toLowerCase())
            .filter(Boolean)
        )
      );

      const updated = await updateScheduledTask(task.id, {
        prompt: prompt.trim(),
        tags: normalizedTags,
      });
      onSaved(updated);
      onClose();
    } catch (e: any) {
      setError(e?.message || 'Failed to update prompt');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="st-modal-overlay" onClick={onClose}>
      <div className="st-modal" onClick={(e) => e.stopPropagation()}>
        <div className="st-modal-header">
          <h2>Edit Task Prompt</h2>
          <button className="st-modal-close" onClick={onClose}>&times;</button>
        </div>

        <div className="st-modal-body">
          {error && <div className="st-modal-error">{error}</div>}

          <label className="st-form-label">
            Task
            <input type="text" value={task.name} disabled />
          </label>

          <label className="st-form-label">
            Prompt <span className="st-required">*</span>
            <textarea
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              rows={12}
              placeholder="What should Margot do?"
            />
          </label>

          <label className="st-form-label">
            Tags (comma-separated)
            <input
              type="text"
              value={tagsInput}
              onChange={(e) => setTagsInput(e.target.value)}
              placeholder="newsletter, firecrawl"
            />
          </label>
        </div>

        <div className="st-modal-footer">
          <button className="st-btn-secondary" onClick={onClose}>Cancel</button>
          <button className="st-btn-primary" onClick={handleSave} disabled={saving}>
            {saving ? 'Saving...' : 'Save Prompt'}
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
  const [upgrading, setUpgrading] = useState(false);

  const effective = detail ?? task;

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

  const handleUpgrade = async (preset: string) => {
    setUpgrading(true);
    try {
      await updateScheduledTask(task.id, { execution_preset: preset });
      const refreshed = await getScheduledTask(task.id);
      setDetail(refreshed);
    } catch (e) {
      logger.error('Upgrade failed:', e);
    } finally {
      setUpgrading(false);
    }
  };

  const handleUpgradeAndResume = async (preset: string) => {
    setUpgrading(true);
    try {
      await updateScheduledTask(task.id, { execution_preset: preset });
      if (effective.status === 'failed' || effective.status === 'paused') {
        await resumeScheduledTask(task.id);
      }
      const refreshed = await getScheduledTask(task.id);
      setDetail(refreshed);
    } catch (e) {
      logger.error('Upgrade+resume failed:', e);
    } finally {
      setUpgrading(false);
    }
  };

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
          <span style={{ color: STATUS_COLORS[effective.status] }}>{effective.status.charAt(0).toUpperCase() + effective.status.slice(1)}</span>
        </div>
        <div className="st-detail-row">
          <span className="st-detail-label">Preset</span>
          <span>
            <span style={{ textTransform: 'capitalize' }}>{effective.execution_preset}{effective.continuation_enabled ? ' (continuation)' : ''}</span>
            {effective.runtime_needs_upgrade && <span className="st-legacy-badge">upgrade recommended</span>}
          </span>
        </div>
        <div className="st-detail-row">
          <span className="st-detail-label">Runs</span>
          <span>{task.run_count} ({task.error_count} errors)</span>
        </div>
        {Array.isArray(task.tags) && task.tags.length > 0 && (
          <div className="st-detail-row">
            <span className="st-detail-label">Tags</span>
            <span>{task.tags.join(', ')}</span>
          </div>
        )}
        {effective.last_error && (
          <div className="st-detail-row st-detail-error">
            <span className="st-detail-label">Last Error</span>
            <span>{effective.last_error}</span>
          </div>
        )}

        {effective.runtime_needs_upgrade && effective.last_error && (
          <div className="st-timeout-recovery">
            <div className="st-timeout-recovery-header">
              <span className="st-timeout-recovery-icon">&#x26A0;</span>
              <span>This task may be timing out. Consider upgrading the runtime preset.</span>
            </div>
            <div className="st-timeout-recovery-actions">
              {['standard', 'long', 'extended'].filter(p => p !== effective.execution_preset).map(p => (
                <button key={p} className="st-timeout-upgrade-btn" onClick={() => handleUpgrade(p)} disabled={upgrading}>
                  Set {p.charAt(0).toUpperCase() + p.slice(1)}
                </button>
              ))}
              {(effective.status === 'failed' || effective.status === 'paused') && (
                <button className="st-timeout-upgrade-btn" onClick={() => handleUpgradeAndResume('standard')} disabled={upgrading}>
                  Upgrade & Resume
                </button>
              )}
            </div>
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
                {(() => {
                  const diagnostics = exec.run_diagnostics;
                  const executionId = diagnostics?.execution_id || exec.id;
                  const diagnosticStatus = diagnostics?.status || exec.status;
                  const diagnosticDuration = diagnostics?.duration_ms ?? exec.duration_ms;
                  const injectedSkills = normalizeDiagnosticList(diagnostics?.injected_skills);
                  const autoTags = normalizeDiagnosticList(diagnostics?.auto_derived_tags);
                  const hasDiagnostics = Boolean(
                    diagnostics
                    || injectedSkills.length > 0
                    || autoTags.length > 0
                  );

                  return (
                    <>
                <div className="st-exec-header">
                  <span
                    className="st-exec-status"
                    style={{
                      color: exec.status === 'ok' ? '#22c55e' : exec.status === 'timeout' ? '#f59e0b' : exec.status === 'cancelled' ? '#6b7280' : '#dc2626',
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
                  {exec.slice_count > 1 && <span>{exec.slice_count} slices</span>}
                  {exec.max_runtime_reached && <span style={{ color: '#f59e0b' }}>max runtime</span>}
                </div>

                {hasDiagnostics && (
                  <div className="st-exec-diagnostics">
                    <div className="st-exec-diagnostics-title">Run Diagnostics</div>
                    <div className="st-exec-diagnostics-row">
                      <span className="st-exec-diagnostics-label">Execution ID</span>
                      <code className="st-exec-diagnostics-value" title={executionId}>{executionId}</code>
                    </div>
                    <div className="st-exec-diagnostics-row">
                      <span className="st-exec-diagnostics-label">Status</span>
                      <span className="st-exec-diagnostics-value">{diagnosticStatus.toUpperCase()}</span>
                    </div>
                    <div className="st-exec-diagnostics-row">
                      <span className="st-exec-diagnostics-label">Duration</span>
                      <span className="st-exec-diagnostics-value">{formatDuration(diagnosticDuration)}</span>
                    </div>
                    {autoTags.length > 0 && (
                      <div className="st-exec-diagnostics-row">
                        <span className="st-exec-diagnostics-label">Auto Tags</span>
                        <span className="st-exec-diagnostics-value">{autoTags.join(', ')}</span>
                      </div>
                    )}
                    {injectedSkills.length > 0 && (
                      <div className="st-exec-diagnostics-row">
                        <span className="st-exec-diagnostics-label">Injected Skills</span>
                        <span className="st-exec-diagnostics-value">{injectedSkills.join(', ')}</span>
                      </div>
                    )}
                  </div>
                )}
                    </>
                  );
                })()}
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
  const [deleteTarget, setDeleteTarget] = useState<ScheduledTask | null>(null);
  const [editPromptTarget, setEditPromptTarget] = useState<ScheduledTask | null>(null);
  const pollRef = useRef<number | undefined>(undefined);

  const loadTasks = useCallback(async () => {
    try {
      const data: TaskListResponse = await fetchScheduledTasks();
      setTasks(data.tasks);
      setCounts(data.counts);
    } catch (e) {
      logger.error('Failed to load tasks:', e);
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
    (t) => {
      const query = search.toLowerCase();
      const tagText = Array.isArray(t.tags) ? t.tags.join(' ').toLowerCase() : '';
      return (
        t.name.toLowerCase().includes(query) ||
        (t.description || '').toLowerCase().includes(query) ||
        tagText.includes(query)
      );
    }
  );

  const handlePauseResume = async (task: ScheduledTask) => {
    try {
      if (task.status === 'active') {
        const updated = await pauseScheduledTask(task.id);
        if (updated.is_running || updated.cancellation_requested_at) {
          setRunInfo(`Pausing "${task.name}" and stopping current run...`);
          setTimeout(() => setRunInfo(null), 4000);
        }
      } else {
        await resumeScheduledTask(task.id);
      }
      loadTasks();
    } catch (e) {
      logger.error('Pause/resume failed:', e);
    }
    setMenuOpenId(null);
  };

  const [runInfo, setRunInfo] = useState<string | null>(null);

  const handleRunNow = async (task: ScheduledTask) => {
    try {
      const result = await runScheduledTask(task.id);
      if (result.status === 'already_running') {
        setRunInfo(`"${task.name}" is already running`);
        setTimeout(() => setRunInfo(null), 3000);
      }
      loadTasks();
    } catch (e) {
      logger.error('Run now failed:', e);
    }
    setMenuOpenId(null);
  };

  const handleStopRun = async (task: ScheduledTask) => {
    try {
      const result = await stopScheduledTask(task.id);
      setRunInfo(result.status === 'not_running'
        ? `"${task.name}" is not currently running`
        : `Stopping "${task.name}"...`);
      setTimeout(() => setRunInfo(null), 4000);
      loadTasks();
    } catch (e) {
      logger.error('Stop run failed:', e);
    }
    setMenuOpenId(null);
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    try {
      await deleteScheduledTask(deleteTarget.id);
      if (selectedTask?.id === deleteTarget.id) setSelectedTask(null);
      setRunInfo(`Deleted "${deleteTarget.name}"`);
      setTimeout(() => setRunInfo(null), 3000);
      await loadTasks();
    } catch (e: any) {
      const detail = e?.message || 'Unknown error';
      logger.error('Delete failed:', e);
      setRunInfo(`Delete failed: ${detail}`);
      setTimeout(() => setRunInfo(null), 5000);
    } finally {
      setDeleteTarget(null);
    }
    setMenuOpenId(null);
  };

  const handlePromptSaved = async (updated: ScheduledTask) => {
    setTasks((prev) => prev.map((t) => (t.id === updated.id ? { ...t, ...updated } : t)));
    setSelectedTask((prev) => (prev && prev.id === updated.id ? { ...prev, ...updated } : prev));
    setRunInfo(`Updated prompt for "${updated.name}"`);
    setTimeout(() => setRunInfo(null), 3000);
    await loadTasks();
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

      {/* Run info banner */}
      {runInfo && (
        <div className="st-info-banner" style={{ margin: '0 0 8px 0', padding: '8px 16px', background: 'rgba(245, 158, 11, 0.1)', borderRadius: '8px', color: '#f59e0b', fontSize: '13px' }}>
          {runInfo}
        </div>
      )}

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
              filtered.map((task, i) => {
                const leaseActive = !task.lease_expires_at || new Date(task.lease_expires_at).getTime() > Date.now();
                const isRunning = task.is_running && leaseActive;
                const isStopping = isRunning && !!task.cancellation_requested_at;
                return (
                <div
                  key={task.id}
                  className={`st-row ${i % 2 === 0 ? 'st-row-alt' : ''} ${selectedTask?.id === task.id ? 'st-row-selected' : ''}`}
                  onClick={() => setSelectedTask(task)}
                >
                  <div className="st-col st-col-name">
                    <span className="st-task-name">
                      {isRunning && !isStopping && <span className="st-running-dot" title="Running" />}
                      {isStopping && <span className="st-stopping-dot" title="Stopping" />}
                      {task.name}
                    </span>
                    <span className="st-task-desc">{task.description || ''}</span>
                    <div className="st-row-chips">
                      <span className="st-chip st-chip-preset">
                        {task.execution_preset}
                      </span>
                      {task.continuation_enabled && (
                        <span className="st-chip st-chip-continuation">continuation</span>
                      )}
                      {task.runtime_needs_upgrade && (
                        <span className="st-chip st-chip-risk">timeout risk</span>
                      )}
                      {Array.isArray(task.tags) && task.tags.slice(0, 2).map((tag) => (
                        <span key={`${task.id}-tag-${tag}`} className="st-chip">{tag}</span>
                      ))}
                    </div>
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
                          <button onClick={() => setEditPromptTarget(task)}>Edit Prompt</button>
                          {isRunning ? (
                            task.cancellation_requested_at ? (
                              <button disabled style={{ color: '#f59e0b', opacity: 0.7, cursor: 'default' }}>
                                Stopping...
                              </button>
                            ) : (
                              <button onClick={() => handleStopRun(task)} style={{ color: '#ef4444' }}>
                                Stop Run
                              </button>
                            )
                          ) : (
                            <button onClick={() => handleRunNow(task)}>Run Now</button>
                          )}
                          <button className="st-delete-btn" onClick={() => setDeleteTarget(task)}>Delete</button>
                        </div>
                      )}
                    </div>
                  </span>
                </div>
                );
              })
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

      {deleteTarget && (
        <div className="st-modal-overlay" onClick={() => setDeleteTarget(null)}>
          <div className="st-modal" onClick={(e) => e.stopPropagation()}>
            <div className="st-modal-header">
              <h2>Delete Scheduled Task</h2>
              <button className="st-modal-close" onClick={() => setDeleteTarget(null)}>&times;</button>
            </div>
            <div className="st-modal-body">
              <p style={{ color: 'rgba(255,255,255,0.78)', lineHeight: 1.5, margin: '0 0 18px 0' }}>
                Delete "{deleteTarget.name}"? This cannot be undone.
              </p>
              <div className="st-modal-footer" style={{ margin: '0 -20px -12px -20px' }}>
                <button className="st-btn-secondary" onClick={() => setDeleteTarget(null)}>
                  Cancel
                </button>
                <button
                  className="st-btn-primary"
                  onClick={confirmDelete}
                  style={{ background: '#dc2626', color: '#fff' }}
                >
                  Delete Task
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {editPromptTarget && (
        <EditPromptModal
          task={editPromptTarget}
          onClose={() => setEditPromptTarget(null)}
          onSaved={handlePromptSaved}
        />
      )}
    </div>
  );
}
