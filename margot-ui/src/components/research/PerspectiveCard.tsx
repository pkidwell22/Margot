/**
 * Perspective Card
 * Shows a research perspective with its subagent status
 */

import React from 'react';
import { Perspective, SubagentStatus } from '../../hooks/useDeepResearch';

interface PerspectiveCardProps {
  perspective: Perspective;
  status?: SubagentStatus;
}

const STATUS_LABELS: Record<string, string> = {
  pending: 'Waiting...',
  searching: 'Searching...',
  evaluating: 'Evaluating...',
  extracting: 'Extracting...',
  iterating: 'Refining...',
  complete: 'Complete',
  failed: 'Failed'
};

export const PerspectiveCard: React.FC<PerspectiveCardProps> = ({
  perspective,
  status
}) => {
  const statusClass = status?.status || 'pending';
  const coverage = status?.coverage || 0;

  return (
    <div className={`perspective-card ${statusClass}`}>
      <div className="perspective-header">
        <h4>{perspective.name}</h4>
        <span className={`perspective-status ${statusClass}`}>
          {STATUS_LABELS[statusClass]}
        </span>
      </div>

      <p className="perspective-description">{perspective.description}</p>

      {status && status.status !== 'pending' && (
        <div className="perspective-metrics">
          <div className="metric">
            <span className="metric-value">{status.sources_count}</span>
            <span className="metric-label">sources</span>
          </div>
          <div className="metric">
            <span className="metric-value">{status.findings_count}</span>
            <span className="metric-label">findings</span>
          </div>
          <div className="metric">
            <span className="metric-value">{Math.round(coverage * 100)}%</span>
            <span className="metric-label">coverage</span>
          </div>
        </div>
      )}

      {/* Coverage Progress */}
      {status && status.status !== 'pending' && status.status !== 'failed' && (
        <div className="coverage-bar">
          <div
            className="coverage-fill"
            style={{ width: `${coverage * 100}%` }}
          />
        </div>
      )}

      {/* Key Questions */}
      {perspective.key_questions.length > 0 && (
        <div className="perspective-questions">
          <span className="questions-label">Exploring:</span>
          <ul>
            {perspective.key_questions.slice(0, 2).map((q, i) => (
              <li key={i}>{q}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};
