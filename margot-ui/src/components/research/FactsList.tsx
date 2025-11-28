/**
 * Facts List
 * Shows extracted findings
 */

import React from 'react';
import { Finding } from '../../hooks/useDeepResearch';

interface FactsListProps {
  findings: Finding[];
  maxVisible?: number;
}

const CONFIDENCE_COLORS: Record<string, string> = {
  high: '#22c55e',
  medium: '#eab308',
  low: '#f97316',
  unverified: '#6b7280'
};

export const FactsList: React.FC<FactsListProps> = ({
  findings,
  maxVisible = 8
}) => {
  const visibleFindings = findings.slice(-maxVisible).reverse();

  return (
    <div className="facts-list">
      {visibleFindings.map((finding, index) => (
        <div
          key={finding.id}
          className="fact-item"
          style={{ animationDelay: `${index * 50}ms` }}
        >
          <div
            className="fact-confidence"
            style={{ backgroundColor: CONFIDENCE_COLORS[finding.confidence] }}
            title={`${finding.confidence} confidence`}
          />
          <p className="fact-content">{finding.content}</p>
          <span className="fact-sources">
            {finding.source_count} source{finding.source_count !== 1 ? 's' : ''}
          </span>
        </div>
      ))}
    </div>
  );
};
