/**
 * Specialized Deep Research Dashboard (Part 2)
 * Four-agent architecture: Explorer, Analyst, Synthesizer, Specialist
 */

import React, { useState } from 'react';
import { useSpecializedResearch, SpecializedAgentType } from '../../hooks/useSpecializedResearch';
import { useUserManager } from '../../utils/userManager';
import { AgentStatusGrid } from './AgentStatusGrid';
import { SpecializedSourcesFeed } from './SpecializedSourcesFeed';
import { SpecializedFactsList } from './SpecializedFactsList';
import { SpecializedResearchReport } from './SpecializedResearchReport';
import './specialized-research.css';

interface SpecializedResearchDashboardProps {
  onClose?: () => void;
}

export const SpecializedResearchDashboard: React.FC<SpecializedResearchDashboardProps> = ({
  onClose
}) => {
  const { userId } = useUserManager();
  const [query, setQuery] = useState('');
  const [isExpanded, setIsExpanded] = useState(false);

  const {
    startResearch,
    cancelResearch,
    resetState,
    isResearching,
    progress,
    sources,
    facts,
    agentStatuses,
    report,
    error,
  } = useSpecializedResearch();

  const handleStart = (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim().length >= 5) {
      startResearch(query.trim(), userId);
      setIsExpanded(true);
    }
  };

  const handleNewResearch = () => {
    resetState();
    setQuery('');
    setIsExpanded(false);
  };

  // Show report if complete
  if (report) {
    return (
      <div className="specialized-research-dashboard">
        <div className="dashboard-header">
          <button
            className="new-research-button"
            onClick={handleNewResearch}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="19" y1="12" x2="5" y2="12" />
              <polyline points="12 19 5 12 12 5" />
            </svg>
            New Research
          </button>
          {onClose && (
            <button className="close-button" onClick={onClose}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          )}
        </div>
        <SpecializedResearchReport report={report} />
      </div>
    );
  }

  // Collapsed trigger button
  if (!isExpanded && !isResearching) {
    return (
      <button
        className="research-trigger-button"
        onClick={() => setIsExpanded(true)}
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="11" cy="11" r="8" />
          <line x1="21" y1="21" x2="16.65" y2="16.65" />
          <line x1="11" y1="8" x2="11" y2="14" />
          <line x1="8" y1="11" x2="14" y2="11" />
        </svg>
        Deep Research
      </button>
    );
  }

  return (
    <div className="specialized-research-dashboard">
      {/* Header */}
      <div className="dashboard-header">
        <h2>
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          Specialized Deep Research
        </h2>
        {onClose && (
          <button className="close-button" onClick={onClose}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        )}
      </div>

      {/* Query Input */}
      {!isResearching && !error && (
        <form onSubmit={handleStart} className="research-query-form">
          <div className="query-input-wrapper">
            <textarea
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="What would you like to research? Be specific for better results..."
              className="research-query-input"
              rows={3}
              disabled={isResearching}
              autoFocus
            />
            <div className="input-footer">
              <span className="char-count">{query.length} / 2000</span>
              <div className="input-actions">
                <button
                  type="button"
                  onClick={() => setIsExpanded(false)}
                  className="cancel-button"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={query.trim().length < 5}
                  className="start-button"
                >
                  Start Research
                </button>
              </div>
            </div>
          </div>
        </form>
      )}

      {/* Error State */}
      {error && (
        <div className="research-error">
          <span className="error-icon">⚠️</span>
          <span className="error-message">{error}</span>
          <button onClick={handleNewResearch} className="retry-button">
            Try Again
          </button>
        </div>
      )}

      {/* Progress & Research UI */}
      {(isResearching || progress) && !error && (
        <>
          {/* Progress Bar */}
          <div className="research-progress">
            <div className="progress-bar-container">
              <div
                className="progress-bar"
                style={{ width: `${progress?.progress_percent || 0}%` }}
              />
            </div>
            <div className="progress-content">
              <span className="progress-percent">
                {progress?.progress_percent || 0}%
              </span>
              <span className="progress-message">
                {progress?.message || 'Initializing...'}
              </span>
              {isResearching && (
                <button onClick={cancelResearch} className="cancel-research-button">
                  Cancel
                </button>
              )}
            </div>
            <div className="progress-stats">
              <span>{progress?.sources_found || 0} sources</span>
              <span className="stat-divider">•</span>
              <span>{progress?.facts_extracted || 0} facts</span>
            </div>
          </div>

          {/* Agent Status Grid */}
          <AgentStatusGrid statuses={agentStatuses} currentAgent={progress?.current_agent} />

          {/* Sources & Facts Feeds */}
          <div className="research-feeds">
            <SpecializedSourcesFeed sources={sources} />
            <SpecializedFactsList facts={facts} />
          </div>
        </>
      )}
    </div>
  );
};

export default SpecializedResearchDashboard;
