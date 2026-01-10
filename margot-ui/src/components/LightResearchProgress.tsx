/**
 * LightResearchProgress - Real-time 4-agent progress display for Light Research
 * Shows each specialized agent's status during the research process
 */

import React from 'react';
import { LightResearchProgress as ProgressState, AgentType, AgentProgress } from '../hooks/useChat';
import './LightResearchProgress.css';

interface LightResearchProgressProps {
  progress: ProgressState;
}

// Single color for all agents - matches logo green
const AGENT_COLOR = 'rgb(34, 197, 94)';

const AGENT_INFO: Record<AgentType, { label: string; role: string }> = {
  explorer: {
    label: 'Explorer',
    role: 'Broad Discovery',
  },
  analyst: {
    label: 'Analyst',
    role: 'Fact Verification',
  },
  synthesizer: {
    label: 'Synthesizer',
    role: 'Pattern Recognition',
  },
  specialist: {
    label: 'Specialist',
    role: 'Domain Expertise',
  },
};

const AGENT_ORDER: AgentType[] = ['explorer', 'analyst', 'synthesizer', 'specialist'];

const StatusIndicator: React.FC<{ status: AgentProgress['status']; color: string }> = ({ status, color }) => {
  if (status === 'pending') {
    return <div className="status-dot pending" />;
  }
  if (status === 'running') {
    return (
      <div className="status-spinner" style={{ borderTopColor: color }}>
        <div className="spinner-inner" />
      </div>
    );
  }
  if (status === 'complete') {
    return (
      <div className="status-check" style={{ backgroundColor: color }}>
        <svg viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="3">
          <polyline points="20 6 9 17 4 12" />
        </svg>
      </div>
    );
  }
  if (status === 'error') {
    return (
      <div className="status-error">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <line x1="18" y1="6" x2="6" y2="18" />
          <line x1="6" y1="6" x2="18" y2="18" />
        </svg>
      </div>
    );
  }
  return null;
};

const AgentColumn: React.FC<{ agent: AgentType; progress: AgentProgress }> = ({ agent, progress }) => {
  const info = AGENT_INFO[agent];

  return (
    <div
      className={`agent-column ${progress.status}`}
      style={{ '--agent-color': AGENT_COLOR } as React.CSSProperties}
    >
      <div className="agent-header">
        <StatusIndicator status={progress.status} color={AGENT_COLOR} />
        <div className="agent-info">
          <span className="agent-name">{info.label}</span>
          <span className="agent-role">{info.role}</span>
        </div>
      </div>

      <div className="agent-metrics">
        {progress.status === 'pending' && (
          <span className="waiting-text">Waiting...</span>
        )}

        {progress.status === 'running' && (
          <>
            {progress.iteration !== undefined && (
              <div className="metric">
                <span className="metric-label">Iteration</span>
                <span className="metric-value">{progress.iteration}</span>
              </div>
            )}
            {progress.toolCalls !== undefined && (
              <div className="metric">
                <span className="metric-label">Tool Calls</span>
                <span className="metric-value">{progress.toolCalls}</span>
              </div>
            )}
            {progress.sources !== undefined && (
              <div className="metric">
                <span className="metric-label">Sources</span>
                <span className="metric-value">{progress.sources}</span>
              </div>
            )}
            {progress.facts !== undefined && (
              <div className="metric">
                <span className="metric-label">Facts</span>
                <span className="metric-value">{progress.facts}</span>
              </div>
            )}
          </>
        )}

        {progress.status === 'complete' && (
          <>
            <div className="metric">
              <span className="metric-label">Sources</span>
              <span className="metric-value">{progress.sources || 0}</span>
            </div>
            <div className="metric">
              <span className="metric-label">Facts</span>
              <span className="metric-value">{progress.facts || 0}</span>
            </div>
            {progress.executionTime !== undefined && (
              <div className="metric">
                <span className="metric-label">Time</span>
                <span className="metric-value">{progress.executionTime.toFixed(1)}s</span>
              </div>
            )}
          </>
        )}

        {progress.status === 'error' && (
          <span className="error-text">{progress.error || 'Failed'}</span>
        )}
      </div>
    </div>
  );
};

export const LightResearchProgress: React.FC<LightResearchProgressProps> = ({ progress }) => {
  if (!progress.isActive) {
    return null;
  }

  // Check if all agents are complete or errored (not pending/running)
  const allDone = AGENT_ORDER.every(agent =>
    progress.agents[agent].status === 'complete' || progress.agents[agent].status === 'error'
  );

  return (
    <div className="light-research-progress">
      <div className="progress-header">
        <h3>{allDone ? 'Light Research Complete' : 'Light Research in Progress'}</h3>
        <span className="progress-subtitle">
          {allDone ? 'All agents finished' : '4 specialized agents researching in parallel'}
        </span>
      </div>

      <div className="agents-grid">
        {AGENT_ORDER.map(agent => (
          <AgentColumn
            key={agent}
            agent={agent}
            progress={progress.agents[agent]}
          />
        ))}
      </div>
    </div>
  );
};

export default LightResearchProgress;
