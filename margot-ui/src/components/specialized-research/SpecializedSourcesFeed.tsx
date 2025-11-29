/**
 * Specialized Sources Feed - Real-time display of discovered sources
 */

import React from 'react';
import { SpecializedSource } from '../../hooks/useSpecializedResearch';

interface SpecializedSourcesFeedProps {
  sources: SpecializedSource[];
  maxVisible?: number;
}

const CREDIBILITY_COLORS = {
  high: '#22c55e',
  medium: '#eab308',
  low: '#ef4444',
};

export const SpecializedSourcesFeed: React.FC<SpecializedSourcesFeedProps> = ({
  sources,
  maxVisible = 10
}) => {
  const visibleSources = sources.slice(-maxVisible).reverse();
  const hiddenCount = sources.length - maxVisible;

  if (sources.length === 0) {
    return (
      <div className="sources-feed sources-feed-empty">
        <div className="empty-state">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <p>Searching for sources...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="sources-feed">
      <div className="feed-header">
        <h3>Sources ({sources.length})</h3>
        {hiddenCount > 0 && (
          <span className="more-indicator">+{hiddenCount} more</span>
        )}
      </div>

      <div className="sources-list">
        {visibleSources.map((source, index) => (
          <div
            key={`${source.url}-${index}`}
            className="source-item"
            style={{ animationDelay: `${index * 50}ms` }}
          >
            <div className="source-credibility">
              <span
                className="credibility-dot"
                style={{ backgroundColor: CREDIBILITY_COLORS[source.credibility] }}
                title={`Credibility: ${source.credibility}`}
              />
            </div>

            <div className="source-content">
              <a
                href={source.url}
                target="_blank"
                rel="noopener noreferrer"
                className="source-title"
              >
                {source.title || source.domain}
              </a>
              <div className="source-meta">
                <span className="source-domain">{source.domain}</span>
                {source.type && source.type !== 'web' && (
                  <span className="source-type">{source.type}</span>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
