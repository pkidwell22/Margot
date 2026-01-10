/**
 * Sources Feed
 * Live feed of discovered sources
 */

import React from 'react';
import { Source } from '../../hooks/useDeepResearch';

interface SourcesFeedProps {
  sources: Source[];
  maxVisible?: number;
}

export const SourcesFeed: React.FC<SourcesFeedProps> = ({
  sources,
  maxVisible = 10
}) => {
  // Show most recent first
  const visibleSources = sources.slice(-maxVisible).reverse();

  return (
    <div className="sources-feed">
      {visibleSources.map((source, index) => (
        <div
          key={source.id}
          className="source-item"
          style={{ animationDelay: `${index * 50}ms` }}
        >
          <div className="source-favicon">
            <img
              src={`https://www.google.com/s2/favicons?domain=${source.domain}&sz=32`}
              alt=""
              onError={(e) => {
                (e.target as HTMLImageElement).style.display = 'none';
              }}
            />
          </div>
          <div className="source-content">
            <a
              href={source.url}
              target="_blank"
              rel="noopener noreferrer"
              className="source-title"
            >
              {source.title.length > 60
                ? source.title.slice(0, 60) + '...'
                : source.title}
            </a>
            <span className="source-domain">{source.domain}</span>
          </div>
          <div className="source-relevance">
            {Math.round(source.relevance * 100)}%
          </div>
        </div>
      ))}
    </div>
  );
};
