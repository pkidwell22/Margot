import { useEffect, useMemo, useState } from 'react';
import { ArrowUp, FolderTree, GitBranch, MoreHorizontal, Plus, Share2 } from 'lucide-react';
import { findCodeProjectAndSession } from './codeWorkspaceData';

interface CodePageProps {
  selectedSessionId: string;
  sidePanelsOnly?: boolean;
}

export function CodePage({ selectedSessionId, sidePanelsOnly = false }: CodePageProps) {
  const { project, session } = useMemo(() => findCodeProjectAndSession(selectedSessionId), [selectedSessionId]);
  const [draft, setDraft] = useState('Refine the desktop code workspace layout and swap the chat library for project-based coding sessions.');

  useEffect(() => {
    setDraft(`Continue ${session.mode.toLowerCase()} work for ${session.title}.`);
  }, [session.mode, session.title]);

  const sidePanels = (
    <>
      <section className="code-pane code-pane-review">
        <div className="code-pane-toolbar">
          <div className="code-tab-row">
            <button type="button" className="code-tab active">Review</button>
            <button type="button" className="code-tab-add" aria-label="Add review surface">
              <Plus size={14} />
            </button>
          </div>
          <div className="code-review-summary">{session.reviewSummary}</div>
        </div>

        <div className="code-review-body">
          {session.changeCount === 0 ? (
            <div className="code-review-empty">
              <div className="code-review-empty-title">No changes yet</div>
              <p className="code-review-empty-copy">Track, review, and undo changes in this project once the coding runtime lands.</p>
              <button type="button" className="code-review-empty-btn">Create Git repository</button>
            </div>
          ) : (
            <div className="code-review-list">
              {session.focusFiles.map((file) => (
                <div key={file} className="code-review-item">
                  <span>{file}</span>
                  <span className="code-review-delta">+{Math.max(1, file.length % 9)}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      <section className="code-pane code-pane-files">
        <div className="code-pane-toolbar">
          <div>
            <div className="code-pane-overline">Project files</div>
            <div className="code-files-title-row">
              <FolderTree size={15} />
              <span>{project.name}</span>
            </div>
          </div>
          <div className="code-files-branch">
            <GitBranch size={13} />
            <span>{session.branch}</span>
          </div>
        </div>

        <div className="code-file-tree">
          {project.tree.map((entry) => {
            const normalizedEntry = entry.endsWith('/') ? entry.slice(0, -1) : entry;
            const isActive = session.focusFiles.some((file) => file.endsWith(normalizedEntry));

            return (
              <div key={entry} className={`code-file-row ${isActive ? 'active' : ''}`}>
                <span className="code-file-caret">&gt;</span>
                <span>{entry}</span>
              </div>
            );
          })}
        </div>

        <div className="code-file-focus-card">
          <div className="code-file-focus-title">Focus files</div>
          <div className="code-file-focus-list">
            {session.focusFiles.map((file) => (
              <span key={file} className="code-file-focus-chip">{file}</span>
            ))}
          </div>
        </div>

        <div className="code-file-footer">
          <button type="button" className="code-toolbar-btn code-toolbar-btn-ghost">
            <Share2 size={14} />
            <span>Export context</span>
          </button>
        </div>
      </section>
    </>
  );

  if (sidePanelsOnly) {
    return sidePanels;
  }

  return (
    <div className="code-workspace-page">
      <div className="code-workspace-shell">
        <section className="code-pane code-pane-main">
          <div className="code-pane-toolbar code-pane-toolbar-main">
            <div className="code-native-header-copy">
              <h1 className="code-pane-title">{session.title}</h1>
              <p className="code-native-subtitle">Project-scoped coding conversation with the same pacing and spacing as Margot desktop chat.</p>
            </div>
            <div className="code-pane-actions">
              <button type="button" className="code-toolbar-btn">Open</button>
              <button type="button" className="code-toolbar-btn">Share</button>
              <button type="button" className="code-toolbar-icon" aria-label="More options">
                <MoreHorizontal size={16} />
              </button>
            </div>
          </div>

          <div className="code-thread-scroll">
            <div className="code-thread-stack">
              {session.entries.map((entry) => (
                <div key={entry.id} className={`code-entry-row code-entry-row-${entry.kind}`}>
                  <article className={`code-entry code-entry-${entry.kind}`}>
                    <div className="code-entry-header">
                      <span className="code-entry-label">{entry.label || entry.kind}</span>
                      {entry.meta ? <span className="code-entry-meta">{entry.meta}</span> : null}
                    </div>
                    <div className="code-entry-body">{entry.content}</div>
                  </article>
                </div>
              ))}
            </div>
          </div>

          <div className="code-composer-shell">
            <div className="input-container code-native-input-container">
              <textarea
                className="code-composer-input"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                placeholder="Describe the next coding step..."
              />
              <div className="code-composer-footer">
                <div className="code-composer-selectors">
                  <span>Build</span>
                  <span>{session.model}</span>
                  <span>High</span>
                  <span className="code-composer-path-chip">{project.rootPath}</span>
                </div>
                <div className="code-composer-actions">
                  <button type="button" className="code-toolbar-icon" aria-label="Add workspace item">
                    <Plus size={16} />
                  </button>
                  <button type="button" className="code-send-btn" aria-label="Send coding prompt">
                    <ArrowUp size={15} />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </section>

        {sidePanels}
      </div>
    </div>
  );
}
