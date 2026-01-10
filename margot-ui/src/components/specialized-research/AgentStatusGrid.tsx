/**
 * Agent Status Grid - Shows status of all 4 specialized agents
 */

import React from 'react';
import { AgentStatus, SpecializedAgentType } from '../../hooks/useSpecializedResearch';

interface AgentStatusGridProps {
  statuses: Record<SpecializedAgentType, AgentStatus>;
  currentAgent?: SpecializedAgentType;
}

const AGENT_INFO: Record<SpecializedAgentType, {
  name: string;
  model: string;
  icon: string;
  description: string;
  color: string;
}> = {
  explorer: {
    name: 'Explorer',
    model: 'GLM-4.6',
    icon: '🔍',
    description: 'Broad discovery & entity mapping',
    color: '#3b82f6',
  },
  analyst: {
    name: 'Analyst',
    model: 'Gemini 2.5',
    icon: '🔬',
    description: 'Claim verification & credibility',
    color: '#10b981',
  },
  synthesizer: {
    name: 'Synthesizer',
    model: 'DeepSeek V3',
    icon: '🔗',
    description: 'Pattern recognition & themes',
    color: '#8b5cf6',
  },
  specialist: {
    name: 'Specialist',
    model: 'MiniMax-M2',
    icon: '🎯',
    description: 'Technical depth & expertise',
    color: '#f59e0b',
  },
};

export const AgentStatusGrid: React.FC<AgentStatusGridProps> = ({
  statuses,
  currentAgent
}) => {
  const agents: SpecializedAgentType[] = ['explorer', 'analyst', 'synthesizer', 'specialist'];

  return (
    <div className="agent-status-grid">
      {agents.map((agentKey) => {
        const info = AGENT_INFO[agentKey];
        const status = statuses[agentKey];
        const isActive = currentAgent === agentKey;

        return (
          <div
            key={agentKey}
            className={`agent-card agent-card-${status.state} ${isActive ? 'agent-card-active' : ''}`}
            style={{
              '--agent-color': info.color,
            } as React.CSSProperties}
          >
            <div className="agent-card-header">
              <span className="agent-icon">{info.icon}</span>
              <div className="agent-title">
                <span className="agent-name">{info.name}</span>
                <span className="agent-model">{info.model}</span>
              </div>
              <div className={`agent-status-indicator status-${status.state}`}>
                {status.state === 'running' && <span className="status-spinner" />}
                {status.state === 'complete' && '✓'}
                {status.state === 'error' && '✗'}
                {status.state === 'pending' && '○'}
              </div>
            </div>

            <p className="agent-description">{info.description}</p>

            {(status.state === 'running' || status.state === 'complete') && (
              <div className="agent-stats">
                <div className="agent-stat">
                  <span className="stat-value">{status.sources_count}</span>
                  <span className="stat-label">Sources</span>
                </div>
                <div className="agent-stat">
                  <span className="stat-value">{status.facts_count}</span>
                  <span className="stat-label">Facts</span>
                </div>
                {status.execution_time && (
                  <div className="agent-stat">
                    <span className="stat-value">{status.execution_time.toFixed(1)}s</span>
                    <span className="stat-label">Time</span>
                  </div>
                )}
              </div>
            )}

            {status.error && (
              <div className="agent-error">{status.error}</div>
            )}
          </div>
        );
      })}
    </div>
  );
};
