/**
 * Specialized Facts List - Display extracted facts with confidence scores
 */

import React, { useState } from 'react';
import { SpecializedFact } from '../../hooks/useSpecializedResearch';

interface SpecializedFactsListProps {
  facts: SpecializedFact[];
  maxVisible?: number;
}

export const SpecializedFactsList: React.FC<SpecializedFactsListProps> = ({
  facts,
  maxVisible = 8
}) => {
  const [expanded, setExpanded] = useState(false);

  const sortedFacts = [...facts].sort((a, b) => b.confidence - a.confidence);
  const visibleFacts = expanded ? sortedFacts : sortedFacts.slice(0, maxVisible);

  if (facts.length === 0) {
    return (
      <div className="facts-list facts-list-empty">
        <div className="empty-state">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
            <line x1="16" y1="13" x2="8" y2="13" />
            <line x1="16" y1="17" x2="8" y2="17" />
            <polyline points="10 9 9 9 8 9" />
          </svg>
          <p>Extracting facts...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="facts-list">
      <div className="feed-header">
        <h3>Key Facts ({facts.length})</h3>
      </div>

      <div className="facts-items">
        {visibleFacts.map((fact) => (
          <div key={fact.id} className="fact-item">
            <div className="fact-confidence">
              <div
                className="confidence-bar"
                style={{ width: `${fact.confidence * 100}%` }}
              />
              <span className="confidence-value">
                {Math.round(fact.confidence * 100)}%
              </span>
            </div>

            <p className="fact-claim">{fact.claim}</p>

            {fact.entities && fact.entities.length > 0 && (
              <div className="fact-entities">
                {fact.entities.slice(0, 3).map((entity, i) => (
                  <span key={i} className="entity-tag">{entity}</span>
                ))}
              </div>
            )}

            {fact.sources && fact.sources.length > 0 && (
              <div className="fact-sources">
                <span className="sources-count">
                  {fact.sources.length} source{fact.sources.length !== 1 ? 's' : ''}
                </span>
              </div>
            )}
          </div>
        ))}
      </div>

      {facts.length > maxVisible && (
        <button
          onClick={() => setExpanded(!expanded)}
          className="facts-toggle"
        >
          {expanded ? 'Show less' : `Show ${facts.length - maxVisible} more`}
        </button>
      )}
    </div>
  );
};
