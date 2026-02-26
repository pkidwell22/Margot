import { useState } from 'react';

interface ScheduledTask {
  id: string;
  name: string;
  description: string;
  schedule: string;
  status: 'active' | 'paused' | 'failed';
  lastRun: string;
  nextRun: string;
}

const DUMMY_TASKS: ScheduledTask[] = [
  { id: '1', name: 'Daily Analytics Report', description: 'Export GA4 metrics to Google Sheets', schedule: 'Every day at 8:00 AM', status: 'active', lastRun: 'Today, 8:00 AM', nextRun: 'Tomorrow, 8:00 AM' },
  { id: '2', name: 'Weekly SEO Audit', description: 'Crawl site and check rankings', schedule: 'Every Monday at 6:00 AM', status: 'active', lastRun: 'Feb 24, 6:00 AM', nextRun: 'Mar 3, 6:00 AM' },
  { id: '3', name: 'Social Media Digest', description: 'Summarize mentions and engagement', schedule: 'Every day at 9:00 PM', status: 'active', lastRun: 'Today, 9:00 PM', nextRun: 'Tomorrow, 9:00 PM' },
  { id: '4', name: 'Product Inventory Sync', description: 'Sync Merchant Center products', schedule: 'Every 6 hours', status: 'active', lastRun: 'Today, 2:00 PM', nextRun: 'Today, 8:00 PM' },
  { id: '5', name: 'Email Campaign Follow-up', description: 'Send reminder to unopened recipients', schedule: 'Every Wed at 10:00 AM', status: 'paused', lastRun: 'Feb 19, 10:00 AM', nextRun: '—' },
  { id: '6', name: 'Database Backup', description: 'Full PostgreSQL backup to cloud', schedule: 'Every day at 3:00 AM', status: 'active', lastRun: 'Today, 3:00 AM', nextRun: 'Tomorrow, 3:00 AM' },
  { id: '7', name: 'Competitor Price Monitor', description: 'Scrape competitor pricing pages', schedule: 'Every 12 hours', status: 'failed', lastRun: 'Feb 24, 6:00 PM', nextRun: 'Retry pending' },
  { id: '8', name: 'Monthly Newsletter', description: 'Generate and send newsletter digest', schedule: '1st of month at 9:00 AM', status: 'paused', lastRun: 'Feb 1, 9:00 AM', nextRun: '—' },
];

const STATUS_COLORS: Record<string, string> = {
  active: 'var(--accent-green, #22c55e)',
  paused: '#f59e0b',
  failed: '#dc2626',
};

export function ScheduledTasksPage() {
  const [search, setSearch] = useState('');

  const filtered = DUMMY_TASKS.filter(
    (t) =>
      t.name.toLowerCase().includes(search.toLowerCase()) ||
      t.description.toLowerCase().includes(search.toLowerCase())
  );

  const counts = {
    active: DUMMY_TASKS.filter((t) => t.status === 'active').length,
    paused: DUMMY_TASKS.filter((t) => t.status === 'paused').length,
    failed: DUMMY_TASKS.filter((t) => t.status === 'failed').length,
    total: DUMMY_TASKS.length,
  };

  return (
    <div className="scheduled-tasks-page">
      {/* Header */}
      <div className="st-header">
        <div className="st-header-left">
          <h1 className="st-title">Scheduled Tasks</h1>
          <p className="st-subtitle">Automate recurring actions with scheduled tasks</p>
        </div>
        <button className="st-new-task-btn">+ New Task</button>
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
            <span className="st-stat-count">{counts.total}</span>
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

      {/* Table */}
      <div className="st-table">
        <div className="st-table-header">
          <span className="st-col st-col-name">TASK NAME</span>
          <span className="st-col st-col-schedule">SCHEDULE</span>
          <span className="st-col st-col-status">STATUS</span>
          <span className="st-col st-col-lastrun">LAST RUN</span>
          <span className="st-col st-col-nextrun">NEXT RUN</span>
          <span className="st-col st-col-actions" />
        </div>

        <div className="st-table-body">
          {filtered.map((task, i) => (
            <div key={task.id} className={`st-row ${i % 2 === 0 ? 'st-row-alt' : ''}`}>
              <div className="st-col st-col-name">
                <span className="st-task-name">{task.name}</span>
                <span className="st-task-desc">{task.description}</span>
              </div>
              <span className="st-col st-col-schedule">{task.schedule}</span>
              <span className="st-col st-col-status">
                <span className="st-status-text" style={{ color: STATUS_COLORS[task.status] }}>
                  {task.status.charAt(0).toUpperCase() + task.status.slice(1)}
                </span>
              </span>
              <span className="st-col st-col-lastrun">{task.lastRun}</span>
              <span className="st-col st-col-nextrun">{task.nextRun}</span>
              <span className="st-col st-col-actions">
                <button className="st-menu-btn" title="Options">•••</button>
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
