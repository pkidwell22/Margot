/**
 * AgentOutputsCollapsible - Displays each agent's raw output in 4 columns
 * Collapsible artifact showing Explorer, Analyst, Synthesizer, Specialist outputs
 */

import React, { useState } from 'react';
import { SubagentOutput, SpecializedAgentType } from '../../hooks/useSpecializedResearch';

interface AgentOutputsCollapsibleProps {
  agentOutputs?: Record<string, SubagentOutput>;
}

const AGENT_INFO: Record<SpecializedAgentType, { label: string; icon: string; color: string }> = {
  explorer: {
    label: 'Explorer',
    icon: '🔭',
    color: '#3b82f6' // blue
  },
  analyst: {
    label: 'Analyst',
    icon: '🔬',
    color: '#8b5cf6' // purple
  },
  synthesizer: {
    label: 'Synthesizer',
    icon: '🧩',
    color: '#10b981' // green
  },
  specialist: {
    label: 'Specialist',
    icon: '🎯',
    color: '#f59e0b' // amber
  },
};

const AGENT_ORDER: SpecializedAgentType[] = ['explorer', 'analyst', 'synthesizer', 'specialist'];

export const AgentOutputsCollapsible: React.FC<AgentOutputsCollapsibleProps> = ({
  agentOutputs
}) => {
  const [isExpanded, setIsExpanded] = useState(false);
  const [expandedAgents, setExpandedAgents] = useState<Set<string>>(new Set());

  if (!agentOutputs || Object.keys(agentOutputs).length === 0) {
    return null;
  }

  const toggleAgent = (agent: string) => {
    setExpandedAgents(prev => {
      const next = new Set(prev);
      if (next.has(agent)) {
        next.delete(agent);
      } else {
        next.add(agent);
      }
      return next;
    });
  };

  const toggleAllAgents = () => {
    if (expandedAgents.size === AGENT_ORDER.length) {
      setExpandedAgents(new Set());
    } else {
      setExpandedAgents(new Set(AGENT_ORDER));
    }
  };

  return (
    <div className="agent-outputs-collapsible">
      <button
        className={`agent-outputs-trigger ${isExpanded ? 'expanded' : ''}`}
        onClick={() => setIsExpanded(!isExpanded)}
      >
        <div className="trigger-left">
          <svg
            className={`chevron ${isExpanded ? 'rotated' : ''}`}
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          >
            <polyline points="9 18 15 12 9 6" />
          </svg>
          <span className="trigger-icon">📊</span>
          <span className="trigger-label">Agent Research Outputs</span>
        </div>
        <div className="trigger-badges">
          {AGENT_ORDER.map(agent => {
            const output = agentOutputs[agent];
            const info = AGENT_INFO[agent];
            return (
              <span
                key={agent}
                className={`agent-badge ${output ? 'has-data' : ''}`}
                style={{ borderColor: info.color }}
              >
                {info.icon}
              </span>
            );
          })}
        </div>
      </button>

      {isExpanded && (
        <div className="agent-outputs-content">
          <div className="outputs-header">
            <span className="outputs-title">Raw outputs from each specialized agent</span>
            <button className="expand-all-btn" onClick={toggleAllAgents}>
              {expandedAgents.size === AGENT_ORDER.length ? 'Collapse All' : 'Expand All'}
            </button>
          </div>

          <div className="agent-outputs-grid">
            {AGENT_ORDER.map(agentType => {
              const output = agentOutputs[agentType];
              const info = AGENT_INFO[agentType];
              const isAgentExpanded = expandedAgents.has(agentType);

              return (
                <div
                  key={agentType}
                  className={`agent-output-column ${isAgentExpanded ? 'expanded' : ''}`}
                  style={{ '--agent-color': info.color } as React.CSSProperties}
                >
                  <div
                    className="agent-column-header"
                    onClick={() => toggleAgent(agentType)}
                  >
                    <div className="agent-title">
                      <span className="agent-icon">{info.icon}</span>
                      <span className="agent-name">{info.label}</span>
                    </div>
                    {output && (
                      <div className="agent-stats">
                        <span>{output.sources.length} sources</span>
                        <span>{output.facts.length} facts</span>
                        <span>{output.execution_time_seconds.toFixed(1)}s</span>
                      </div>
                    )}
                    <svg
                      className={`column-chevron ${isAgentExpanded ? 'rotated' : ''}`}
                      width="14"
                      height="14"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                    >
                      <polyline points="6 9 12 15 18 9" />
                    </svg>
                  </div>

                  {output ? (
                    <div className={`agent-column-content ${isAgentExpanded ? 'show' : ''}`}>
                      {/* Summary */}
                      <div className="output-section">
                        <h5>Summary</h5>
                        <p className="output-summary">{output.summary}</p>
                      </div>

                      {/* Facts */}
                      {output.facts.length > 0 && (
                        <div className="output-section">
                          <h5>Facts ({output.facts.length})</h5>
                          <ul className="output-facts">
                            {output.facts.map((fact, i) => (
                              <li key={i} className="fact-item">
                                <span className="fact-claim">{fact.claim}</span>
                                <span
                                  className="fact-confidence"
                                  style={{
                                    color: fact.confidence >= 0.8 ? '#22c55e' :
                                           fact.confidence >= 0.5 ? '#eab308' : '#ef4444'
                                  }}
                                >
                                  {Math.round(fact.confidence * 100)}%
                                </span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {/* Sources */}
                      {output.sources.length > 0 && (
                        <div className="output-section">
                          <h5>Sources ({output.sources.length})</h5>
                          <ul className="output-sources">
                            {output.sources.map((source, i) => (
                              <li key={i} className="source-item">
                                <a href={source.url} target="_blank" rel="noopener noreferrer">
                                  {source.title}
                                </a>
                                <span className={`credibility-tag ${source.credibility}`}>
                                  {source.credibility}
                                </span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {/* Entities */}
                      {output.entities.length > 0 && (
                        <div className="output-section">
                          <h5>Entities ({output.entities.length})</h5>
                          <div className="output-entities">
                            {output.entities.map((entity, i) => (
                              <span key={i} className="entity-chip">
                                {entity.name}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* Gaps */}
                      {output.gaps.length > 0 && (
                        <div className="output-section gaps-section">
                          <h5>Gaps</h5>
                          <ul>
                            {output.gaps.map((gap, i) => (
                              <li key={i}>{gap}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {/* Contradictions */}
                      {output.contradictions.length > 0 && (
                        <div className="output-section contradictions-section">
                          <h5>Contradictions</h5>
                          <ul>
                            {output.contradictions.map((c, i) => (
                              <li key={i}>{c}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {/* Tool Calls */}
                      <div className="output-footer">
                        <span className="tool-calls">
                          {output.tool_calls_made} tool calls
                        </span>
                      </div>
                    </div>
                  ) : (
                    <div className="agent-column-empty">
                      <span>No output available</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};

export default AgentOutputsCollapsible;
