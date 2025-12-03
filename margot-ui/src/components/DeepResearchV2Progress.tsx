/**
 * DeepResearchV2Progress - Real-time progress display for Deep Research V2
 * Shows phase progress, 4 agent reports in columns, and synthesis status inline in chat
 */

import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import { DeepResearchV2Progress as ProgressState, DeepResearchV2Agent, DeepResearchV2Phase } from '../hooks/useChat';
import './DeepResearchV2Progress.css';

interface DeepResearchV2ProgressProps {
  progress: ProgressState;
  onContinueResearch?: (response: string) => void;
}

// Phase display info
const PHASE_INFO: Record<DeepResearchV2Phase, { label: string; description: string }> = {
  idle: { label: 'Ready', description: 'Preparing research' },
  qualifying: { label: 'Understanding', description: 'Analyzing your query' },
  angle_generation: { label: 'Planning', description: 'Generating research angles' },
  round_1: { label: 'Round 1', description: 'Independent research in progress' },
  summary_extraction: { label: 'Summarizing', description: 'Extracting key findings' },
  round_2: { label: 'Round 2', description: 'Cross-pollination between agents' },
  synthesis: { label: 'Synthesizing', description: 'Creating final synthesis' },
  complete: { label: 'Complete', description: 'Research finished' },
  error: { label: 'Error', description: 'Something went wrong' },
};

// Single color for all agents - matches logo green
const AGENT_COLOR = 'rgb(34, 197, 94)';

const StatusIndicator: React.FC<{ status: DeepResearchV2Agent['status'] }> = ({ status }) => {
  if (status === 'pending') {
    return <div className="drv2-status-dot pending" />;
  }
  if (status === 'running') {
    return (
      <div className="drv2-status-spinner" style={{ borderTopColor: AGENT_COLOR }}>
        <div className="spinner-inner" />
      </div>
    );
  }
  if (status === 'complete') {
    return (
      <div className="drv2-status-check" style={{ backgroundColor: AGENT_COLOR }}>
        <svg viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="3">
          <polyline points="20 6 9 17 4 12" />
        </svg>
      </div>
    );
  }
  if (status === 'error') {
    return (
      <div className="drv2-status-error">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <line x1="18" y1="6" x2="6" y2="18" />
          <line x1="6" y1="6" x2="18" y2="18" />
        </svg>
      </div>
    );
  }
  return null;
};

export const DeepResearchV2Progress: React.FC<DeepResearchV2ProgressProps> = ({ progress, onContinueResearch }) => {
  const [clarificationResponse, setClarificationResponse] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!progress.isActive) {
    return null;
  }

  const handleSubmitClarification = async () => {
    if (!clarificationResponse.trim() || !onContinueResearch) return;
    setIsSubmitting(true);
    try {
      await onContinueResearch(clarificationResponse);
      setClarificationResponse('');
    } finally {
      setIsSubmitting(false);
    }
  };

  const phaseInfo = PHASE_INFO[progress.phase];

  // Format elapsed time
  const formatTime = (seconds: number) => {
    if (seconds < 60) return `${seconds.toFixed(1)}s`;
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}m ${secs.toFixed(0)}s`;
  };

  return (
    <div className="deep-research-v2-progress">
      {/* Header */}
      <div className="drv2-header">
        <div className="drv2-header-left">
          <h3>Deep Research</h3>
          {progress.originalQuery && (
            <p className="drv2-query">"{progress.originalQuery}"</p>
          )}
        </div>
        <div className="drv2-header-right">
          <span className="drv2-metric-badge">
            <strong>{progress.totalSources}</strong> sources
          </span>
          <span className="drv2-metric-badge">
            <strong>{progress.totalFindings}</strong> findings
          </span>
          <span className="drv2-metric-badge">
            <strong>{formatTime(progress.elapsedSeconds)}</strong>
          </span>
        </div>
      </div>

      {/* Phase Progress */}
      {progress.phase !== 'idle' && progress.phase !== 'complete' && (
        <div className="drv2-phase-section">
          <div className="drv2-phase-info">
            <span className={`drv2-phase-badge phase-${progress.phase}`}>
              {phaseInfo.label}
            </span>
            <span className="drv2-phase-desc">{phaseInfo.description}</span>
          </div>
          <div className="drv2-progress-bar">
            <div
              className="drv2-progress-fill"
              style={{ width: `${progress.progress}%` }}
            />
          </div>
          {progress.message && (
            <p className="drv2-message">{progress.message}</p>
          )}
        </div>
      )}

      {/* Clarification Questions */}
      {progress.phase === 'qualifying' && progress.clarificationQuestions.length > 0 && (
        <div className="drv2-clarification">
          <h4>Before I begin researching, please help me understand:</h4>
          <ul>
            {progress.clarificationQuestions.map((q, i) => (
              <li key={i}>{q}</li>
            ))}
          </ul>
          {onContinueResearch && (
            <div className="drv2-clarification-input">
              <textarea
                value={clarificationResponse}
                onChange={(e) => setClarificationResponse(e.target.value)}
                placeholder="Type your response here..."
                rows={3}
                disabled={isSubmitting}
              />
              <button
                onClick={handleSubmitClarification}
                disabled={!clarificationResponse.trim() || isSubmitting}
                className="drv2-clarification-submit"
              >
                {isSubmitting ? 'Processing...' : 'Continue Research'}
              </button>
            </div>
          )}
        </div>
      )}

      {/* Research Angles - Title and Descriptions */}
      {progress.angles.length > 0 && (
        <div className="drv2-angles-header-section">
          <h4>Research Angles</h4>
          <div className="drv2-angles-overview">
            {progress.angles.map((angle) => {
              const agentId = `agent_${angle.angleId}`;
              const agent = progress.agents[agentId];

              return (
                <div key={angle.angleId} className="drv2-angle-overview-item">
                  <div className="drv2-angle-overview-header">
                    <StatusIndicator status={agent?.status || 'pending'} />
                    <span className="drv2-angle-title">{angle.title}</span>
                  </div>
                  <span className="drv2-angle-desc">{angle.description}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* 4 Agent Reports in Vertical Columns */}
      {progress.angles.length > 0 && (
        <div className="drv2-agent-reports-section">
          <h4>Agent Research Reports</h4>
          <div className="drv2-agent-reports-grid">
            {progress.angles.map((angle) => {
              const agentId = `agent_${angle.angleId}`;
              const agent = progress.agents[agentId];
              const reportContent = agent?.reportContent || '';
              const hasReport = reportContent.trim().length > 0;

              return (
                <div key={angle.angleId} className={`drv2-agent-report-column ${agent?.status || 'pending'}`}>
                  {/* Column Header */}
                  <div className="drv2-report-column-header">
                    <StatusIndicator status={agent?.status || 'pending'} />
                    <div className="drv2-report-column-info">
                      <span className="drv2-report-column-title">{angle.title}</span>
                      <span className="drv2-report-column-model">{agent?.model || 'Pending...'}</span>
                    </div>
                  </div>

                  {/* Metrics Bar */}
                  {agent && (
                    <div className="drv2-report-metrics">
                      <span className="drv2-report-metric">
                        <strong>{agent.searchesCompleted}</strong> searches
                      </span>
                      <span className="drv2-report-metric">
                        <strong>{agent.sourcesFound}</strong> sources
                      </span>
                      <span className="drv2-report-metric">
                        <strong>{agent.reportWordCount}</strong> words
                      </span>
                    </div>
                  )}

                  {/* Report Content */}
                  <div className="drv2-report-content-wrapper">
                    {agent?.status === 'pending' && (
                      <div className="drv2-report-placeholder">
                        <span>Waiting to start...</span>
                      </div>
                    )}

                    {agent?.status === 'running' && !hasReport && (
                      <div className="drv2-report-placeholder">
                        <div className="drv2-typing-indicator">
                          <span></span><span></span><span></span>
                        </div>
                        <span>Researching...</span>
                      </div>
                    )}

                    {agent?.status === 'error' && (
                      <div className="drv2-report-error">
                        <span className="drv2-error-icon">⚠</span>
                        <span>{agent.error || 'Research failed'}</span>
                      </div>
                    )}

                    {hasReport && (
                      <div className="drv2-report-markdown">
                        <ReactMarkdown>{reportContent}</ReactMarkdown>
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Synthesis Section */}
      {(progress.phase === 'synthesis' || progress.phase === 'complete') && progress.synthesisText && (
        <div className="drv2-synthesis-section">
          <h4>Synthesis</h4>
          <div className="drv2-synthesis-content">
            <ReactMarkdown>{progress.synthesisText}</ReactMarkdown>
          </div>
        </div>
      )}

      {/* Error Display */}
      {progress.error && (
        <div className="drv2-error-section">
          <p>Error: {progress.error}</p>
        </div>
      )}

      {/* Complete State */}
      {progress.phase === 'complete' && (
        <div className="drv2-complete-badge">
          <span>Research Complete</span>
        </div>
      )}
    </div>
  );
};

export default DeepResearchV2Progress;
