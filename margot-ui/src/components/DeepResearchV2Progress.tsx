/**
 * DeepResearchV2Progress - Real-time progress display for Deep Research V2
 * Shows phase progress, 4 agent cards, and synthesis status inline in chat
 */

import React from 'react';
import { DeepResearchV2Progress as ProgressState, DeepResearchV2Agent, DeepResearchV2Phase } from '../hooks/useChat';
import './DeepResearchV2Progress.css';

interface DeepResearchV2ProgressProps {
  progress: ProgressState;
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

const AgentCard: React.FC<{ agent: DeepResearchV2Agent; angleTitle: string }> = ({ agent, angleTitle }) => {
  return (
    <div
      className={`drv2-agent-card ${agent.status}`}
      style={{ '--agent-color': AGENT_COLOR } as React.CSSProperties}
    >
      <div className="drv2-agent-header">
        <StatusIndicator status={agent.status} />
        <div className="drv2-agent-info">
          <span className="drv2-agent-name">{angleTitle || `Agent ${agent.agentId}`}</span>
          <span className="drv2-agent-model">{agent.model}</span>
        </div>
      </div>

      <div className="drv2-agent-metrics">
        {agent.status === 'pending' && (
          <span className="drv2-waiting-text">Waiting...</span>
        )}

        {agent.status === 'running' && (
          <>
            <div className="drv2-metric">
              <span className="drv2-metric-label">Searches</span>
              <span className="drv2-metric-value">{agent.searchesCompleted}</span>
            </div>
            <div className="drv2-metric">
              <span className="drv2-metric-label">Sources</span>
              <span className="drv2-metric-value">{agent.sourcesFound}</span>
            </div>
            <div className="drv2-metric">
              <span className="drv2-metric-label">Findings</span>
              <span className="drv2-metric-value">{agent.factsExtracted}</span>
            </div>
          </>
        )}

        {agent.status === 'complete' && (
          <>
            <div className="drv2-metric">
              <span className="drv2-metric-label">Sources</span>
              <span className="drv2-metric-value">{agent.sourcesFound}</span>
            </div>
            <div className="drv2-metric">
              <span className="drv2-metric-label">Findings</span>
              <span className="drv2-metric-value">{agent.factsExtracted}</span>
            </div>
            <div className="drv2-metric">
              <span className="drv2-metric-label">Report</span>
              <span className="drv2-metric-value">{agent.reportWordCount} words</span>
            </div>
          </>
        )}

        {agent.status === 'error' && (
          <span className="drv2-error-text">{agent.error || 'Failed'}</span>
        )}
      </div>
    </div>
  );
};

export const DeepResearchV2Progress: React.FC<DeepResearchV2ProgressProps> = ({ progress }) => {
  if (!progress.isActive) {
    return null;
  }

  const phaseInfo = PHASE_INFO[progress.phase];
  const agentList = Object.values(progress.agents);
  const hasAgents = agentList.length > 0;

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
          <h4>Clarifying Questions</h4>
          <ul>
            {progress.clarificationQuestions.map((q, i) => (
              <li key={i}>{q}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Research Angles */}
      {progress.angles.length > 0 && (
        <div className="drv2-angles">
          <h4>Research Angles</h4>
          <div className="drv2-angles-list">
            {progress.angles.map((angle) => (
              <div key={angle.angleId} className="drv2-angle-item">
                <span className="drv2-angle-title">{angle.title}</span>
                <span className="drv2-angle-desc">{angle.description}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Agent Cards */}
      {hasAgents && (
        <div className="drv2-agents-grid">
          {agentList.map((agent) => {
            const angle = progress.angles.find(a => a.angleId === parseInt(agent.agentId.replace('agent_', ''), 10));
            return (
              <AgentCard
                key={agent.agentId}
                agent={agent}
                angleTitle={angle?.title || agent.angleTitle}
              />
            );
          })}
        </div>
      )}

      {/* Synthesis Status */}
      {(progress.phase === 'synthesis' || progress.phase === 'complete') && (
        <div className="drv2-synthesis-section">
          <h4>
            {progress.phase === 'synthesis' ? 'Synthesizing...' : 'Synthesis Complete'}
          </h4>

          {progress.consensusPoints.length > 0 && (
            <div className="drv2-consensus">
              <h5>Consensus Points</h5>
              <ul>
                {progress.consensusPoints.map((point, i) => (
                  <li key={i}>{point}</li>
                ))}
              </ul>
            </div>
          )}

          {progress.keyInsights.length > 0 && (
            <div className="drv2-insights">
              <h5>Key Insights</h5>
              <ul>
                {progress.keyInsights.map((insight, i) => (
                  <li key={i}>{insight}</li>
                ))}
              </ul>
            </div>
          )}

          {progress.disagreements.length > 0 && (
            <div className="drv2-disagreements">
              <h5>Points of Disagreement</h5>
              <ul>
                {progress.disagreements.map((d, i) => (
                  <li key={i}>{d}</li>
                ))}
              </ul>
            </div>
          )}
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
