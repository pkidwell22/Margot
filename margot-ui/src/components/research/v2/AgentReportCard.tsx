/**
 * Agent Report Card Component
 * Displays a complete research report from a single agent
 */

import React, { useState } from 'react';
import {
  ResearchReport,
  AngleAssignment,
  AgentProgress,
  getModelDisplayName,
  ConfidenceLevel,
} from './types';
import { CrossReferenceItem } from './CrossReferenceItem';

interface AgentReportCardProps {
  report?: ResearchReport;
  angle: AngleAssignment;
  progress?: AgentProgress;
}

const StatusIndicator: React.FC<{ status: string }> = ({ status }) => {
  const colors: Record<string, string> = {
    pending: '#6b7280',
    running: '#3b82f6',
    complete: '#22c55e',
    error: '#ef4444',
  };

  return (
    <span
      className="status-indicator"
      style={{ backgroundColor: colors[status] || colors.pending }}
    >
      {status}
    </span>
  );
};

const ConfidenceBadge: React.FC<{ confidence: ConfidenceLevel }> = ({ confidence }) => {
  const colors: Record<ConfidenceLevel, string> = {
    high: '#22c55e',
    medium: '#f59e0b',
    low: '#ef4444',
    unverified: '#6b7280',
  };

  return (
    <span
      className="confidence-badge"
      style={{ backgroundColor: colors[confidence] }}
    >
      {confidence}
    </span>
  );
};

export const AgentReportCard: React.FC<AgentReportCardProps> = ({
  report,
  angle,
  progress,
}) => {
  const [isExpanded, setIsExpanded] = useState(false);

  const status = progress?.status || (report ? 'complete' : 'pending');
  const model = progress?.model || report?.agentModel || angle.assignedAgent;

  return (
    <div className={`agent-report-card ${isExpanded ? 'expanded' : ''}`}>
      {/* Header */}
      <div className="report-header">
        <div className="agent-info">
          <span className="agent-name">{getModelDisplayName(model)}</span>
          <span className="agent-model-id">{model}</span>
        </div>
        <StatusIndicator status={status} />
      </div>

      {/* Angle Assignment */}
      <div className="angle-assignment">
        <h4>Angle: {angle.title}</h4>
        <p className="angle-description">{angle.description}</p>
      </div>

      <div className="report-divider" />

      {/* Progress (when researching) */}
      {progress && status === 'running' && (
        <div className="agent-progress">
          <div className="progress-stats">
            <span>Searches: {progress.searchesCompleted}</span>
            <span>Sources: {progress.sourcesFound}</span>
            <span>Facts: {progress.factsExtracted}</span>
          </div>
          <div className="progress-bar">
            <div
              className="progress-fill"
              style={{ width: `${Math.min(100, progress.searchesCompleted * 10)}%` }}
            />
          </div>
        </div>
      )}

      {/* Report Content (when complete) */}
      {report && (
        <div className="report-content">
          {/* Executive Summary */}
          <section className="report-section">
            <h5>Executive Summary</h5>
            <p>{report.executiveSummary}</p>
          </section>

          {/* Key Findings */}
          <section className="report-section">
            <h5>Key Findings ({report.findings.length})</h5>
            <ul className="findings-list">
              {report.findings.slice(0, isExpanded ? undefined : 2).map((finding, i) => (
                <li key={i} className="finding-item">
                  <div className="finding-header">
                    <span className="finding-claim">{finding.claim}</span>
                    <ConfidenceBadge confidence={finding.confidence} />
                  </div>
                  {isExpanded && finding.evidence && (
                    <p className="finding-evidence">{finding.evidence}</p>
                  )}
                </li>
              ))}
              {!isExpanded && report.findings.length > 2 && (
                <li className="finding-more">
                  +{report.findings.length - 2} more findings
                </li>
              )}
            </ul>
          </section>

          {/* Expanded sections */}
          {isExpanded && (
            <>
              {/* Contradictions */}
              {report.contradictions.length > 0 && (
                <section className="report-section">
                  <h5>Contradictions & Debates</h5>
                  <ul>
                    {report.contradictions.map((c, i) => (
                      <li key={i}>{c}</li>
                    ))}
                  </ul>
                </section>
              )}

              {/* Information Gaps */}
              {report.informationGaps.length > 0 && (
                <section className="report-section">
                  <h5>Information Gaps</h5>
                  <ul>
                    {report.informationGaps.map((g, i) => (
                      <li key={i}>{g}</li>
                    ))}
                  </ul>
                </section>
              )}

              {/* Novel Insights */}
              {report.novelInsights.length > 0 && (
                <section className="report-section">
                  <h5>Novel Insights</h5>
                  <ul>
                    {report.novelInsights.map((n, i) => (
                      <li key={i}>{n}</li>
                    ))}
                  </ul>
                </section>
              )}
            </>
          )}

          {/* Sources */}
          <section className="report-section">
            <h5>Sources ({report.sources.length})</h5>
            {isExpanded ? (
              <ul className="sources-list">
                {report.sources.map((source, i) => (
                  <li key={i} className="source-item">
                    <a href={source.url} target="_blank" rel="noopener noreferrer">
                      {source.title || source.url}
                    </a>
                    <span className={`tier-badge tier-${source.credibilityTier}`}>
                      Tier {source.credibilityTier}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="sources-preview">
                {report.sources.length} sources from{' '}
                {new Set(report.sources.map(s => new URL(s.url).hostname)).size} domains
              </p>
            )}
          </section>
        </div>
      )}

      <div className="report-divider" />

      {/* Cross-References (Round 2) */}
      {report?.crossReferences && report.crossReferences.length > 0 && (
        <div className="cross-references">
          <h5>Connections to Other Angles</h5>
          {report.crossReferences.map((cr, i) => (
            <CrossReferenceItem key={i} crossRef={cr} />
          ))}
        </div>
      )}

      {report && <div className="report-divider" />}

      {/* Metrics */}
      {report && (
        <div className="report-metrics">
          <div className="metric-badge">
            <span className="label">Searches</span>
            <span className="value">{report.searchesPerformed}</span>
          </div>
          <div className="metric-badge">
            <span className="label">Time</span>
            <span className="value">{report.executionTimeSeconds.toFixed(0)}s</span>
          </div>
          <div className="metric-badge">
            <span className="label">Words</span>
            <span className="value">{report.wordCount.toLocaleString()}</span>
          </div>
        </div>
      )}

      {/* Expand/Collapse */}
      {report && (
        <button
          className="expand-toggle"
          onClick={() => setIsExpanded(!isExpanded)}
        >
          {isExpanded ? 'Show Less' : 'Show More'}
        </button>
      )}
    </div>
  );
};
