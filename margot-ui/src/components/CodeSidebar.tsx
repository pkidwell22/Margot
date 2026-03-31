import { FolderOpen, Plus, Search } from 'lucide-react';
import { CodeProject } from './codeWorkspaceData';

interface CodeSidebarProps {
  currentPage: 'chat' | 'tasks' | 'code' | 'configuration';
  onPageChange: (page: 'chat' | 'tasks' | 'code' | 'configuration') => void;
  projects: CodeProject[];
  selectedSessionId: string;
  onSelectSession: (sessionId: string) => void;
}

export function CodeSidebar({
  currentPage,
  onPageChange,
  projects,
  selectedSessionId,
  onSelectSession,
}: CodeSidebarProps) {
  return (
    <div className="code-sidebar-shell">
      <div className="sidebar-nav">
        <button
          className={`sidebar-nav-item ${currentPage === 'chat' ? 'active' : ''}`}
          onClick={() => onPageChange('chat')}
        >
          <span>Chat</span>
        </button>
        <button
          className={`sidebar-nav-item ${currentPage === 'code' ? 'active' : ''}`}
          onClick={() => onPageChange('code')}
        >
          <span>Code</span>
        </button>
        <button
          className={`sidebar-nav-item ${currentPage === 'tasks' ? 'active' : ''}`}
          onClick={() => onPageChange('tasks')}
        >
          <span>Scheduled Tasks</span>
        </button>
        <button
          className={`sidebar-nav-item ${currentPage === 'configuration' ? 'active' : ''}`}
          onClick={() => onPageChange('configuration')}
        >
          <span>Configuration</span>
        </button>
      </div>

      <div className="code-sidebar-header">
        <div>
          <div className="code-sidebar-kicker">Coding Sessions</div>
          <div className="code-sidebar-title">Projects</div>
        </div>
        <button type="button" className="code-sidebar-add-btn" aria-label="Create coding session">
          <Plus size={14} />
        </button>
      </div>

      <button type="button" className="code-sidebar-search-btn">
        <Search size={13} />
        <span>Search coding sessions</span>
      </button>

      <button type="button" className="code-sidebar-new-session-btn">
        <Plus size={14} />
        <span>New session</span>
      </button>

      <div className="code-project-list">
        {projects.map((project) => (
          <section key={project.id} className="code-project-group">
            <div className="code-project-header">
              <div className="code-project-badge" style={{ background: project.accent }} />
              <div className="code-project-meta">
                <div className="code-project-name">{project.name}</div>
                <div className="code-project-path">{project.rootPath}</div>
              </div>
              <FolderOpen size={14} className="code-project-icon" />
            </div>

            <div className="code-session-list">
              {project.sessions.map((session) => {
                const isActive = session.id === selectedSessionId;
                return (
                  <button
                    key={session.id}
                    type="button"
                    className={`code-session-item ${isActive ? 'active' : ''}`}
                    onClick={() => onSelectSession(session.id)}
                  >
                    <div className="code-session-title-row">
                      <span className="code-session-title">{session.title}</span>
                      <span className="code-session-updated">{session.updatedLabel}</span>
                    </div>
                    <div className="code-session-subrow">
                      <span>{session.mode}</span>
                      <span>{session.branch}</span>
                      <span>{session.messageCount} msgs</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
