/**
 * Main Deep Research Dashboard
 * Shows research progress and results
 */

import React, { useState } from 'react';
import { useDeepResearch, ResearchOptions } from '../../hooks/useDeepResearch';
import { PhaseProgress } from './PhaseProgress';
import { PerspectiveCard } from './PerspectiveCard';
import { SourcesFeed } from './SourcesFeed';
import { FactsList } from './FactsList';
import { ResearchReport } from './ResearchReport';
import './DeepResearch.css';

interface DeepResearchDashboardProps {
  userId: string;
  onClose?: () => void;
}

export const DeepResearchDashboard: React.FC<DeepResearchDashboardProps> = ({
  userId,
  onClose
}) => {
  const { state, isResearching, startResearch, cancelResearch, reset } = useDeepResearch();
  const [query, setQuery] = useState('');
  const [options, setOptions] = useState<ResearchOptions>({
    maxPerspectives: 4,
    includeMemory: true,
    includeDrive: false,
    includeGmail: false
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim() && !isResearching) {
      startResearch(query.trim(), userId, options);
    }
  };

  const handleNewResearch = () => {
    reset();
    setQuery('');
  };

  // Show report if complete
  if (state.isComplete && state.finalReport) {
    return (
      <div className="deep-research-dashboard">
        <div className="research-header">
          <h2>Research Complete</h2>
          <div className="research-actions">
            <button onClick={handleNewResearch} className="research-button secondary">
              New Research
            </button>
            {onClose && (
              <button onClick={onClose} className="research-button">
                Close
              </button>
            )}
          </div>
        </div>

        <div className="research-stats">
          <span>{state.sources.length} sources</span>
          <span>•</span>
          <span>{state.findings.length} findings</span>
          <span>•</span>
          <span>{state.perspectives.length} perspectives</span>
          <span>•</span>
          <span>{state.duration.toFixed(1)}s</span>
        </div>

        <ResearchReport
          report={state.finalReport}
          citations={state.citations}
        />
      </div>
    );
  }

  return (
    <div className="deep-research-dashboard">
      {/* Header */}
      <div className="research-header">
        <h2>Deep Research</h2>
        {onClose && !isResearching && (
          <button onClick={onClose} className="research-close-button">×</button>
        )}
      </div>

      {/* Query Input */}
      {!isResearching && state.phase === 'idle' && (
        <form onSubmit={handleSubmit} className="research-form">
          <div className="research-input-container">
            <textarea
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="What would you like to research? Be specific for best results..."
              className="research-input"
              rows={3}
            />
          </div>

          <div className="research-options">
            <label className="research-option">
              <input
                type="checkbox"
                checked={options.includeMemory}
                onChange={(e) => setOptions({ ...options, includeMemory: e.target.checked })}
              />
              Include past conversations
            </label>
            <label className="research-option">
              <input
                type="checkbox"
                checked={options.includeDrive}
                onChange={(e) => setOptions({ ...options, includeDrive: e.target.checked })}
              />
              Search Google Drive
            </label>
            <label className="research-option">
              <input
                type="checkbox"
                checked={options.includeGmail}
                onChange={(e) => setOptions({ ...options, includeGmail: e.target.checked })}
              />
              Search Gmail
            </label>
          </div>

          <button
            type="submit"
            className="research-submit-button"
            disabled={!query.trim()}
          >
            Start Deep Research
          </button>
        </form>
      )}

      {/* Progress Dashboard */}
      {(isResearching || state.phase !== 'idle') && !state.isComplete && (
        <div className="research-progress-dashboard">
          {/* Phase Progress */}
          <PhaseProgress
            phase={state.phase}
            progress={state.progress}
            message={state.message}
          />

          {/* Cancel Button */}
          {isResearching && (
            <button onClick={cancelResearch} className="research-cancel-button">
              Cancel Research
            </button>
          )}

          {/* Perspectives Grid */}
          {state.perspectives.length > 0 && (
            <div className="perspectives-section">
              <h3>Research Perspectives</h3>
              <div className="perspectives-grid">
                {state.perspectives.map((perspective) => {
                  const subagent = Array.from(state.subagents.values())
                    .find(s => s.perspective === perspective.name);

                  return (
                    <PerspectiveCard
                      key={perspective.id}
                      perspective={perspective}
                      status={subagent}
                    />
                  );
                })}
              </div>
            </div>
          )}

          {/* Live Feeds */}
          <div className="research-feeds">
            {/* Sources */}
            {state.sources.length > 0 && (
              <div className="feed-section">
                <h3>Sources ({state.sources.length})</h3>
                <SourcesFeed sources={state.sources} />
              </div>
            )}

            {/* Findings */}
            {state.findings.length > 0 && (
              <div className="feed-section">
                <h3>Key Findings ({state.findings.length})</h3>
                <FactsList findings={state.findings} />
              </div>
            )}
          </div>

          {/* Error Display */}
          {state.error && (
            <div className="research-error">
              <p>Error: {state.error}</p>
              <button onClick={handleNewResearch} className="research-button">
                Try Again
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
