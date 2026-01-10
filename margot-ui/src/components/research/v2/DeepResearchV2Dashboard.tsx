/**
 * Deep Research V2 Dashboard
 * Main component for displaying enhanced research with 4 agents
 */

import React, { useState } from 'react';
import { useDeepResearchV2 } from '../../../hooks/useDeepResearchV2';
import { AnglesOverview } from './AnglesOverview';
import { AgentReportCard } from './AgentReportCard';
import { SynthesisSection } from './SynthesisSection';
import { ResearchPhase } from './types';
import './DeepResearchV2.css';

interface DeepResearchV2DashboardProps {
  userId: string;
  onClose?: () => void;
}

// Phase display info
const PHASE_INFO: Record<ResearchPhase, { label: string; description: string }> = {
  idle: { label: 'Ready', description: 'Enter a research query to begin' },
  qualifying: { label: 'Understanding', description: 'Analyzing your query' },
  angle_generation: { label: 'Planning', description: 'Generating research angles' },
  round_1: { label: 'Round 1', description: 'Independent research in progress' },
  summary_extraction: { label: 'Summarizing', description: 'Extracting key findings' },
  round_2: { label: 'Round 2', description: 'Cross-pollination between agents' },
  synthesis: { label: 'Synthesizing', description: 'Creating final synthesis' },
  complete: { label: 'Complete', description: 'Research finished' },
  error: { label: 'Error', description: 'Something went wrong' },
};

export const DeepResearchV2Dashboard: React.FC<DeepResearchV2DashboardProps> = ({
  userId,
  onClose,
}) => {
  const {
    state,
    isResearching,
    startResearch,
    continueResearch,
    cancelResearch,
    reset,
  } = useDeepResearchV2();

  const [query, setQuery] = useState('');
  const [clarificationResponse, setClarificationResponse] = useState('');

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim() && !isResearching) {
      startResearch(query.trim(), userId);
    }
  };

  const handleClarificationSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (clarificationResponse.trim()) {
      continueResearch(clarificationResponse.trim());
      setClarificationResponse('');
    }
  };

  const handleNewResearch = () => {
    reset();
    setQuery('');
  };

  const phaseInfo = PHASE_INFO[state.phase];

  return (
    <div className="deep-research-v2-dashboard">
      {/* Header */}
      <div className="dashboard-header">
        <div className="header-left">
          <h2>Deep Research V2</h2>
          {state.originalQuery && (
            <p className="dashboard-query">"{state.originalQuery}"</p>
          )}
        </div>
        <div className="header-right">
          {state.phase !== 'idle' && (
            <div className="dashboard-metrics">
              <span className="metric">
                <strong>{state.totalSources}</strong> sources
              </span>
              <span className="metric">
                <strong>{state.totalFindings}</strong> findings
              </span>
              <span className="metric">
                <strong>{state.elapsedSeconds.toFixed(1)}s</strong>
              </span>
            </div>
          )}
          {onClose && !isResearching && (
            <button onClick={onClose} className="close-button">×</button>
          )}
        </div>
      </div>

      {/* Phase Progress */}
      {state.phase !== 'idle' && state.phase !== 'complete' && (
        <div className="phase-progress">
          <div className="phase-indicator">
            <span className={`phase-badge phase-${state.phase}`}>
              {phaseInfo.label}
            </span>
            <span className="phase-description">{phaseInfo.description}</span>
          </div>
          <div className="progress-bar-container">
            <div
              className="progress-bar-fill"
              style={{ width: `${state.progress}%` }}
            />
          </div>
          <span className="progress-message">{state.message}</span>
        </div>
      )}

      {/* Query Input (idle state) */}
      {state.phase === 'idle' && (
        <form onSubmit={handleSubmit} className="research-form">
          <div className="input-container">
            <textarea
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="What would you like to research? Be specific for best results..."
              className="research-input"
              rows={3}
            />
          </div>
          <div className="form-actions">
            <button
              type="submit"
              className="submit-button"
              disabled={!query.trim()}
            >
              Start Deep Research
            </button>
          </div>
        </form>
      )}

      {/* Clarification Questions */}
      {state.phase === 'qualifying' && state.clarificationQuestions.length > 0 && (
        <div className="clarification-section">
          <h3>Help me understand better</h3>
          <ul className="clarification-questions">
            {state.clarificationQuestions.map((q, i) => (
              <li key={i}>{q}</li>
            ))}
          </ul>
          <form onSubmit={handleClarificationSubmit} className="clarification-form">
            <textarea
              value={clarificationResponse}
              onChange={(e) => setClarificationResponse(e.target.value)}
              placeholder="Your response..."
              className="clarification-input"
              rows={3}
            />
            <button
              type="submit"
              className="submit-button"
              disabled={!clarificationResponse.trim() || isResearching}
            >
              Continue
            </button>
          </form>
        </div>
      )}

      {/* Angles Overview */}
      {state.angles.length > 0 && (
        <AnglesOverview
          angles={state.angles}
          reasoning={state.anglesReasoning}
        />
      )}

      {/* Agent Reports Grid */}
      {state.angles.length > 0 && (
        <div className="agent-reports-grid">
          {state.angles.map((angle) => {
            const agentKey = `agent_${angle.angleId}`;
            const progress = state.agents[agentKey];
            const report = state.reports.find(r => r.agentId === angle.angleId);

            return (
              <AgentReportCard
                key={angle.angleId}
                angle={angle}
                progress={progress}
                report={report}
              />
            );
          })}
        </div>
      )}

      {/* Synthesis Section */}
      {state.isComplete && state.synthesis && (
        <SynthesisSection synthesis={state.synthesis} />
      )}

      {/* Error Display */}
      {state.error && (
        <div className="error-section">
          <p className="error-message">Error: {state.error}</p>
          <button onClick={handleNewResearch} className="retry-button">
            Try Again
          </button>
        </div>
      )}

      {/* Actions */}
      {isResearching && (
        <div className="research-actions">
          <button onClick={cancelResearch} className="cancel-button">
            Cancel Research
          </button>
        </div>
      )}

      {state.isComplete && (
        <div className="research-actions">
          <button onClick={handleNewResearch} className="new-research-button">
            New Research
          </button>
        </div>
      )}
    </div>
  );
};
